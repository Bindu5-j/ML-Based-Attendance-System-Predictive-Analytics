package com.mitt.attendance;

import android.content.Context;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ProgressBar;
import android.widget.TextView;

import com.mitt.attendance.data.SyncState;
import com.mitt.attendance.data.local.NotificationEntity;

import java.util.ArrayList;
import java.util.List;

/**
 * Offline-first Notification History:
 * Displays stored notifications immediately from Room and synchronizes updates in background.
 */
public class NotificationsActivity extends BaseActivity {

    private final List<NotificationEntity> items = new ArrayList<>();
    private NoticeAdapter adapter;
    private ProgressBar progress;
    private LinearLayout errorCard, empty;
    private ListView list;
    private TextView error;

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
        setContentView(R.layout.activity_notifications);
        applySystemInsets(null, null);
        setTitle(R.string.notifications_title);
        progress = findViewById(R.id.progress);
        errorCard = findViewById(R.id.error_card);
        error = findViewById(R.id.error);
        empty = findViewById(R.id.empty);
        list = findViewById(R.id.list);
        adapter = new NoticeAdapter(this, items);
        list.setAdapter(adapter);
        findViewById(R.id.retry_button).setOnClickListener(v -> triggerSync());

        loadLocal(false);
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
        repo().loadNotificationsLocal(rows -> {
            if (gone()) return;
            show(progress, false);
            items.clear();
            List<String> ids = new ArrayList<>();
            if (rows != null) {
                items.addAll(rows);
                for (NotificationEntity n : rows) {
                    if (n.noticeId != null && !n.noticeId.isEmpty()) ids.add(n.noticeId);
                }
            }
            if (!ids.isEmpty()) prefs().addNoticesShown(ids);
            adapter.notifyDataSetChanged();
            show(errorCard, false);
            show(empty, items.isEmpty());
            show(list, !items.isEmpty());

            if (triggerSync) {
                triggerSync();
            }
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
                repo().markNotificationsSeenIfOnline();
                loadLocal(false);
            } else if (state == SyncState.OFFLINE && items.isEmpty()) {
                error.setText(getString(R.string.initial_sync_body));
                show(errorCard, true);
                show(empty, false);
                show(list, false);
            }
        });
    }

    static int kindText(String kind) {
        if (kind == null) return R.string.kind_announcement;
        switch (kind) {
            case "attendance": return R.string.kind_attendance;
            case "shortage": return R.string.kind_shortage;
            case "leave": return R.string.kind_leave;
            case "absence_reason": return R.string.kind_absence_reason;
            default: return R.string.kind_announcement;
        }
    }

    static final class NoticeAdapter extends BaseAdapter {
        private final List<NotificationEntity> data;
        private final LayoutInflater inflater;
        private final Context context;

        private static final class ViewHolder {
            final TextView kind, title, body, time;
            final View bar;

            ViewHolder(View v) {
                kind = v.findViewById(R.id.notice_kind);
                title = v.findViewById(R.id.notice_title);
                body = v.findViewById(R.id.notice_body);
                time = v.findViewById(R.id.notice_time);
                bar = v.findViewById(R.id.notice_bar);
            }
        }

        NoticeAdapter(Context context, List<NotificationEntity> data) {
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
            return position;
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
                v = inflater.inflate(R.layout.item_notice, parent, false);
                h = new ViewHolder(v);
                v.setTag(h);
            } else {
                h = (ViewHolder) v.getTag();
            }
            NotificationEntity o = data.get(position);
            boolean important = o.important;
            String kind = o.kind == null ? "announcement" : o.kind;
            String label = context.getString(kindText(kind));
            if (o.fromAuthor != null && !o.fromAuthor.isEmpty()) label += " · " + o.fromAuthor;
            h.kind.setText(label);
            h.title.setText(o.title == null ? "" : o.title);
            h.body.setText(o.body == null ? "" : o.body);
            h.time.setText(Format.dateTime(o.createdAt == null ? "" : o.createdAt));
            h.bar.setBackgroundColor(context.getColor(important ? R.color.margin_red
                    : "attendance".equals(kind) ? R.color.rule : R.color.action));
            return v;
        }
    }
}
