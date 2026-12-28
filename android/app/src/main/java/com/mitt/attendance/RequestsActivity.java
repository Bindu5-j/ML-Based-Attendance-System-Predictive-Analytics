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
import android.widget.BaseAdapter;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ProgressBar;
import android.widget.TextView;

import com.mitt.attendance.data.AttendanceSyncWorker;
import com.mitt.attendance.data.SyncState;
import com.mitt.attendance.data.local.AbsenceRequestEntity;

import java.util.ArrayList;
import java.util.List;

/**
 * Offline-first Absence Explanations screen:
 * Displays synced requests from Room alongside locally queued offline submissions ("Pending sync").
 */
public class RequestsActivity extends BaseActivity {

    private final List<AbsenceRequestEntity> items = new ArrayList<>();
    private RequestAdapter adapter;
    private ProgressBar progress;
    private LinearLayout errorCard, empty;
    private ListView list;
    private TextView error;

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
        setContentView(R.layout.activity_requests);
        progress = findViewById(R.id.progress);
        errorCard = findViewById(R.id.error_card);
        error = findViewById(R.id.error);
        empty = findViewById(R.id.empty);
        list = findViewById(R.id.list);
        adapter = new RequestAdapter(this, items);
        list.setAdapter(adapter);
        findViewById(R.id.retry_button).setOnClickListener(v -> triggerSync());

        loadLocal(false);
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

    @Override
    protected void onResume() {
        super.onResume();
        if (prefs().token() == null) {
            goToLogin();
            return;
        }
        if (prefs().isSessionExpiredLocally()) {
            handleSessionExpired();
            return;
        }
        loadLocal(true);
    }

    private void loadLocal(boolean triggerSync) {
        repo().loadAbsenceRequestsLocal(rows -> {
            if (gone()) return;
            show(progress, false);
            items.clear();
            if (rows != null) items.addAll(rows);
            adapter.notifyDataSetChanged();
            show(errorCard, false);
            show(empty, items.isEmpty());
            show(list, !items.isEmpty());
            if (triggerSync) triggerSync();
        });
    }

    private void triggerSync() {
        show(progress, items.isEmpty());
        repo().syncNow(null, (state, lastSyncedAt, authExpired) -> {
            if (gone()) return;
            if (authExpired) {
                handleSessionExpired();
                return;
            }
            show(progress, state == SyncState.SYNCING && items.isEmpty());
            if (state == SyncState.ONLINE) {
                show(errorCard, false);
                loadLocal(false);
            } else if (state == SyncState.OFFLINE && items.isEmpty()) {
                error.setText(getString(R.string.initial_sync_body));
                show(errorCard, true);
                show(empty, false);
                show(list, false);
            }
        });
    }

    static final class RequestAdapter extends BaseAdapter {
        private final List<AbsenceRequestEntity> data;
        private final LayoutInflater inflater;
        private final Context context;

        private static final class ViewHolder {
            final TextView cls, status, reason, attachment, note;

            ViewHolder(View v) {
                cls = v.findViewById(R.id.request_class);
                status = v.findViewById(R.id.request_status);
                reason = v.findViewById(R.id.request_reason);
                attachment = v.findViewById(R.id.request_attachment);
                note = v.findViewById(R.id.request_note);
            }
        }

        RequestAdapter(Context context, List<AbsenceRequestEntity> data) {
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
            AbsenceRequestEntity r = data.get(position);
            return r.serverId != null ? r.serverId : r.localId.hashCode();
        }

        @Override
        public boolean isEnabled(int position) {
            return false;
        }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            View v = convertView;
            ViewHolder h;
            if (v == null) {
                v = inflater.inflate(R.layout.item_request, parent, false);
                h = new ViewHolder(v);
                v.setTag(h);
            } else {
                h = (ViewHolder) v.getTag();
            }
            AbsenceRequestEntity r = data.get(position);
            boolean pendingSync = AbsenceRequestEntity.SYNC_PENDING.equals(r.syncState);
            boolean failedSync = AbsenceRequestEntity.SYNC_FAILED.equals(r.syncState);

            String statusText;
            int colorRes;
            if (pendingSync) {
                statusText = context.getString(R.string.pending_sync_label);
                colorRes = R.color.amber;
            } else if (failedSync) {
                statusText = Format.requestStatusLabel("sync_failed");
                colorRes = R.color.margin_red;
            } else {
                String st = r.status == null ? "pending" : r.status;
                statusText = Format.requestStatusLabel(st);
                colorRes = "approved".equals(st) ? R.color.present
                        : "rejected".equals(st) ? R.color.margin_red : R.color.amber;
            }

            String dateStr = Format.date(r.sessionDate == null ? "" : r.sessionDate);
            String subj = r.subjectCode == null ? "" : r.subjectCode;
            h.cls.setText(dateStr.isEmpty() ? subj : subj + " · " + dateStr);
            h.status.setText(statusText);
            h.status.setTextColor(context.getColor(colorRes));
            h.reason.setText(r.reason == null ? "" : r.reason);

            h.attachment.setVisibility(r.hasAttachment ? View.VISIBLE : View.GONE);
            if (r.hasAttachment) {
                h.attachment.setText(context.getString(R.string.attached,
                        r.attachmentName == null ? "" : r.attachmentName));
            }
            if (failedSync && r.lastError != null && !r.lastError.isEmpty()) {
                h.note.setText(r.lastError);
                h.note.setVisibility(View.VISIBLE);
            } else if (r.reviewNote != null && !r.reviewNote.isEmpty()) {
                h.note.setText(context.getString(R.string.review_note,
                        r.reviewerName == null ? "" : r.reviewerName, r.reviewNote));
                h.note.setVisibility(View.VISIBLE);
            } else {
                h.note.setVisibility(View.GONE);
            }
            return v;
        }
    }
}
