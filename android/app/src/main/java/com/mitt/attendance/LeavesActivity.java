package com.mitt.attendance;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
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
import com.mitt.attendance.data.local.LeaveRequestEntity;

import java.util.ArrayList;
import java.util.List;

/**
 * Offline-first Leave Certificates screen:
 * Displays synced leave records from Room alongside locally saved offline drafts ("Waiting to sync").
 */
public class LeavesActivity extends BaseActivity {

    private final List<LeaveRequestEntity> items = new ArrayList<>();
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable refresh = this::triggerSync;
    private LeaveAdapter adapter;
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
        setContentView(R.layout.activity_leaves);
        progress = findViewById(R.id.progress);
        errorCard = findViewById(R.id.error_card);
        error = findViewById(R.id.error);
        empty = findViewById(R.id.empty);
        list = findViewById(R.id.list);
        adapter = new LeaveAdapter(this, items);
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

    @Override
    protected void onPause() {
        super.onPause();
        handler.removeCallbacks(refresh);
    }

    private void loadLocal(boolean triggerSync) {
        handler.removeCallbacks(refresh);
        repo().loadLeaveRequestsLocal(rows -> {
            if (gone()) return;
            show(progress, false);
            items.clear();
            boolean checking = false;
            if (rows != null) {
                for (LeaveRequestEntity o : rows) {
                    items.add(o);
                    if (LeaveRequestEntity.SYNC_SYNCED.equals(o.syncState) && "Being checked".equals(o.stage)) {
                        checking = true;
                    }
                }
            }
            adapter.notifyDataSetChanged();
            show(errorCard, false);
            show(empty, items.isEmpty());
            show(list, !items.isEmpty());
            if (checking) handler.postDelayed(refresh, 4000);
            if (triggerSync) triggerSync();
        });
    }

    private void triggerSync() {
        handler.removeCallbacks(refresh);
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

    static final class LeaveAdapter extends BaseAdapter {
        private final List<LeaveRequestEntity> data;
        private final LayoutInflater inflater;
        private final Context context;

        private static final class ViewHolder {
            final TextView dates, stage, reason, effect, file, note;

            ViewHolder(View v) {
                dates = v.findViewById(R.id.leave_dates);
                stage = v.findViewById(R.id.leave_stage);
                reason = v.findViewById(R.id.leave_reason);
                effect = v.findViewById(R.id.leave_effect);
                file = v.findViewById(R.id.leave_file);
                note = v.findViewById(R.id.leave_note);
            }
        }

        LeaveAdapter(Context context, List<LeaveRequestEntity> data) {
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
            LeaveRequestEntity r = data.get(position);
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
                v = inflater.inflate(R.layout.item_leave, parent, false);
                h = new ViewHolder(v);
                v.setTag(h);
            } else {
                h = (ViewHolder) v.getTag();
            }
            LeaveRequestEntity r = data.get(position);
            boolean pendingSync = LeaveRequestEntity.SYNC_PENDING.equals(r.syncState);
            boolean failedSync = LeaveRequestEntity.SYNC_FAILED.equals(r.syncState);

            String status = r.status == null ? "pending" : r.status;
            int days = r.days;
            h.dates.setText(Format.dateRange(r.startDate, r.endDate) + " · "
                    + context.getResources().getQuantityString(R.plurals.leave_days, days, days));

            if (pendingSync) {
                h.stage.setText(R.string.waiting_to_sync);
                h.stage.setTextColor(context.getColor(R.color.amber));
            } else if (failedSync) {
                h.stage.setText(Format.requestStatusLabel("sync_failed"));
                h.stage.setTextColor(context.getColor(R.color.margin_red));
            } else {
                h.stage.setText(r.stage == null ? Format.requestStatusLabel(status) : r.stage);
                h.stage.setTextColor(context.getColor("approved".equals(status) ? R.color.present
                        : "rejected".equals(status) ? R.color.margin_red : R.color.amber));
            }

            h.reason.setText(r.reason == null ? "" : r.reason);

            String effect;
            if (pendingSync) {
                effect = context.getString(R.string.pending_sync_label);
            } else if (failedSync) {
                effect = Format.requestStatusLabel("sync_failed");
            } else if ("approved".equals(status)) {
                effect = context.getString(R.string.leave_corrected, r.correctedCount);
            } else if ("pending".equals(status) && r.classesToExcuse != null) {
                effect = context.getString(R.string.leave_to_excuse, r.classesToExcuse);
            } else {
                effect = context.getString(R.string.leave_classes, r.classesCovered);
            }
            h.effect.setText(effect);
            h.file.setText(context.getString(R.string.leave_file, r.fileName == null ? "" : r.fileName));
            if (failedSync && r.lastError != null && !r.lastError.isEmpty()) {
                h.note.setText(r.lastError);
                h.note.setVisibility(View.VISIBLE);
            } else if (r.reviewNote != null && !r.reviewNote.isEmpty()) {
                h.note.setText(context.getString(R.string.leave_note, r.reviewNote));
                h.note.setVisibility(View.VISIBLE);
            } else {
                h.note.setVisibility(View.GONE);
            }
            return v;
        }
    }
}
