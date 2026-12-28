package com.mitt.attendance;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.Build;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.BaseAdapter;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ProgressBar;
import android.widget.Spinner;
import android.widget.TextView;

import com.mitt.attendance.data.AttendanceSyncWorker;
import com.mitt.attendance.data.SyncState;
import com.mitt.attendance.data.local.AttendanceHistoryEntity;

import java.util.ArrayList;
import java.util.List;

/**
 * Offline-first student attendance records:
 * Displays class-by-class attendance directly from Room, supports status & subject filtering offline,
 * shows "Pending sync" for queued explanations, and syncs silently in the background.
 */
public class RecordsActivity extends BaseActivity {

    public static final String EXTRA_ONLY_ABSENT = "only_absent";
    public static final String EXTRA_SUBJECT_ID = "subject_id";
    public static final String EXTRA_SUBJECT_CODE = "subject_code";
    public static final String EXTRA_SUBJECT_TITLE = "subject_title";
    private static final int PAGE_SIZE = 50;
    private static final int REQUEST_SUBMIT = 7;
    private static final String[] FILTER_VALUES = {"", "absent", "present", "excused"};

    private final List<AttendanceHistoryEntity> allFiltered = new ArrayList<>();
    private final List<AttendanceHistoryEntity> visibleItems = new ArrayList<>();
    private RecordAdapter adapter;
    private ListView list;
    private ProgressBar progress;
    private LinearLayout errorCard, skeletonView, emptyCard;
    private TextView error;
    private Button loadMore;
    private Spinner filter;
    private int visibleLimit = PAGE_SIZE;
    private int subjectId = 0;
    private String subjectCode = "";
    private boolean footerAdded = false;

    private final BroadcastReceiver syncReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (!gone()) loadLocal(false);
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        if (prefs().token() == null) {
            goToLogin();
            return;
        }
        if (prefs().isSessionExpiredLocally()) {
            handleSessionExpired();
            return;
        }
        setContentView(R.layout.activity_records);
        applySystemInsets(null, null);

        subjectId = getIntent().getIntExtra(EXTRA_SUBJECT_ID, 0);
        String codeExtra = getIntent().getStringExtra(EXTRA_SUBJECT_CODE);
        subjectCode = codeExtra == null ? "" : codeExtra;
        String subjectTitle = getIntent().getStringExtra(EXTRA_SUBJECT_TITLE);
        if ((subjectId > 0 || !subjectCode.isEmpty()) && subjectTitle != null && !subjectTitle.isEmpty()) {
            setTitle(getString(R.string.records_for_subject, subjectTitle));
        }

        progress = findViewById(R.id.progress);
        errorCard = findViewById(R.id.error_card);
        error = findViewById(R.id.error);
        skeletonView = findViewById(R.id.skeleton_view);
        emptyCard = findViewById(R.id.empty);
        filter = findViewById(R.id.filter);
        list = findViewById(R.id.list);

        loadMore = new Button(this);
        loadMore.setText(R.string.load_more);
        loadMore.setAllCaps(false);
        loadMore.setBackgroundResource(R.drawable.btn_secondary);
        loadMore.setTextColor(getColor(R.color.ink));
        loadMore.setOnClickListener(v -> {
            visibleLimit += PAGE_SIZE;
            applyPageSlice();
        });

        adapter = new RecordAdapter(this, visibleItems);
        list.setAdapter(adapter);
        list.setOnItemClickListener((parent, view, position, id) -> {
            if (position < visibleItems.size()) onRecordTapped(visibleItems.get(position));
        });

        findViewById(R.id.retry_button).setOnClickListener(v -> loadLocal(true));

        ArrayAdapter<CharSequence> filterAdapter = ArrayAdapter.createFromResource(this, R.array.record_filters,
                android.R.layout.simple_spinner_item);
        filterAdapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        filter.setAdapter(filterAdapter);
        if (getIntent().getBooleanExtra(EXTRA_ONLY_ABSENT, false)) filter.setSelection(1);
        filter.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override
            public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                visibleLimit = PAGE_SIZE;
                loadLocal(false);
            }

            @Override
            public void onNothingSelected(AdapterView<?> parent) {
            }
        });

        setSkeletonVisible(skeletonView, true);
        show(list, false);
        loadLocal(true);
    }

    @Override
    protected void onStart() {
        super.onStart();
        IntentFilter f = new IntentFilter(AttendanceSyncWorker.ACTION_SYNC_COMPLETED);
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(syncReceiver, f, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(syncReceiver, f);
        }
    }

    @Override
    protected void onStop() {
        super.onStop();
        try {
            unregisterReceiver(syncReceiver);
        } catch (IllegalArgumentException ignored) {
        }
    }

    private void updateFooter(boolean visible) {
        if (visible && !footerAdded) {
            list.addFooterView(loadMore);
            footerAdded = true;
        } else if (!visible && footerAdded) {
            list.removeFooterView(loadMore);
            footerAdded = false;
        }
    }

    private void loadLocal(boolean triggerSync) {
        int pos = filter.getSelectedItemPosition();
        String statusFilter = (pos >= 0 && pos < FILTER_VALUES.length) ? FILTER_VALUES[pos] : "";
        repo().loadRecordsLocal(statusFilter, subjectCode, rows -> {
            if (gone()) return;
            setSkeletonVisible(skeletonView, false);
            show(progress, false);
            allFiltered.clear();
            if (rows != null) allFiltered.addAll(rows);
            applyPageSlice();
            if (triggerSync) {
                repo().syncNow(null, (state, lastSyncedAt, authExpired) -> {
                    if (gone()) return;
                    if (authExpired) {
                        handleSessionExpired();
                        return;
                    }
                    if (state == SyncState.ONLINE) {
                        show(errorCard, false);
                        loadLocal(false);
                    } else if (state == SyncState.OFFLINE && allFiltered.isEmpty()) {
                        error.setText(getString(R.string.initial_sync_body));
                        show(errorCard, true);
                    }
                });
            }
        });
    }

    private void applyPageSlice() {
        visibleItems.clear();
        int end = Math.min(visibleLimit, allFiltered.size());
        for (int i = 0; i < end; i++) {
            visibleItems.add(allFiltered.get(i));
        }
        adapter.notifyDataSetChanged();
        show(errorCard, false);
        show(emptyCard, visibleItems.isEmpty());
        show(list, !visibleItems.isEmpty());
        updateFooter(!visibleItems.isEmpty() && visibleItems.size() < allFiltered.size());
    }

    private void onRecordTapped(AttendanceHistoryEntity r) {
        String status = r.status;
        String req = r.absenceRequestStatus;
        if (!"absent".equals(status)) {
            toast(getString(R.string.no_reason_needed));
        } else if ("pending_sync".equals(req)) {
            toast(getString(R.string.waiting_to_sync));
        } else if (r.sessionStatus != null && !r.sessionStatus.isEmpty() && !"closed".equals(r.sessionStatus)) {
            toast(getString(R.string.session_not_closed));
        } else if ("pending".equals(req) || "approved".equals(req)) {
            toast(getString(R.string.reason_already, Format.requestStatusLabel(req).toLowerCase()));
        } else {
            Intent i = new Intent(this, SubmitReasonActivity.class);
            i.putExtra(SubmitReasonActivity.EXTRA_ATTENDANCE_ID, r.attendanceId);
            i.putExtra(SubmitReasonActivity.EXTRA_SUBJECT, safe(r.subjectCode) + " · " + safe(r.subjectName));
            i.putExtra(SubmitReasonActivity.EXTRA_DATE, Format.date(r.sessionDate) + ", " + Format.time(r.startTime));
            startActivityForResult(i, REQUEST_SUBMIT);
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQUEST_SUBMIT && resultCode == RESULT_OK) {
            loadLocal(false);
        }
    }

    private static String safe(String s) {
        return s == null ? "" : s;
    }

    /** One row per class: subject, date, status pill, and the state of any absence reason. */
    static final class RecordAdapter extends BaseAdapter {
        private final List<AttendanceHistoryEntity> data;
        private final LayoutInflater inflater;
        private final Context context;

        private static final class ViewHolder {
            final TextView subject, date, status, note;

            ViewHolder(View v) {
                subject = v.findViewById(R.id.record_subject);
                date = v.findViewById(R.id.record_date);
                status = v.findViewById(R.id.record_status);
                note = v.findViewById(R.id.record_note);
            }
        }

        RecordAdapter(Context context, List<AttendanceHistoryEntity> data) {
            this.context = context;
            this.data = data;
            this.inflater = LayoutInflater.from(context);
        }

        @Override
        public int getCount() {
            return data.size();
        }

        @Override
        public Object getItem(int position) {
            return data.get(position);
        }

        @Override
        public long getItemId(int position) {
            return data.get(position).attendanceId;
        }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            View v = convertView;
            ViewHolder h;
            if (v == null) {
                v = inflater.inflate(R.layout.item_record, parent, false);
                h = new ViewHolder(v);
                v.setTag(h);
            } else {
                h = (ViewHolder) v.getTag();
            }
            AttendanceHistoryEntity r = data.get(position);
            String status = r.status == null ? "absent" : r.status;
            h.subject.setText(safe(r.subjectCode) + " · " + safe(r.subjectName));
            StringBuilder subLine = new StringBuilder();
            subLine.append(Format.date(r.sessionDate)).append(", ").append(Format.time(r.startTime));
            if (r.facultyName != null && !r.facultyName.isEmpty()) {
                subLine.append(" · ").append(r.facultyName);
            }
            if (r.sessionTopic != null && !r.sessionTopic.isEmpty()) {
                subLine.append(" · ").append(r.sessionTopic);
            }
            h.date.setText(subLine.toString());
            h.status.setText(Format.statusLabel(status));
            int bg = "present".equals(status) ? R.color.risk_green_bg
                    : "excused".equals(status) ? R.color.risk_yellow_bg : R.color.risk_red_bg;
            int fg = "present".equals(status) ? R.color.risk_green_text
                    : "excused".equals(status) ? R.color.risk_yellow_text : R.color.risk_red_text;
            h.status.setTextColor(context.getColor(fg));
            android.graphics.drawable.Drawable bgD = h.status.getBackground();
            if (bgD instanceof android.graphics.drawable.GradientDrawable) {
                ((android.graphics.drawable.GradientDrawable) bgD.mutate()).setColor(context.getColor(bg));
            }
            String req = r.absenceRequestStatus;
            if ("pending_sync".equals(req)) {
                h.note.setText(R.string.pending_sync_label);
                h.note.setVisibility(View.VISIBLE);
            } else if (req != null && !req.isEmpty()) {
                h.note.setText(context.getString(R.string.reason_state, Format.requestStatusLabel(req)));
                h.note.setVisibility(View.VISIBLE);
            } else if ("absent".equals(status)
                    && (r.sessionStatus == null || r.sessionStatus.isEmpty() || "closed".equals(r.sessionStatus))) {
                h.note.setText(R.string.tap_to_explain);
                h.note.setVisibility(View.VISIBLE);
            } else {
                h.note.setVisibility(View.GONE);
            }
            return v;
        }
    }
}
