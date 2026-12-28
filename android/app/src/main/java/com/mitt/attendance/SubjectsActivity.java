package com.mitt.attendance;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.Build;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import com.mitt.attendance.data.AttendanceSyncWorker;
import com.mitt.attendance.data.SyncState;
import com.mitt.attendance.data.local.SubjectAttendanceEntity;

import java.util.List;

/**
 * Screen 4: Dedicated Subject-Wise Attendance screen (offline-first from Room).
 * Displays Code, Name, Present, Absent, Total, Attendance %, Progress bar, Status pill, and advice;
 * tapping any subject opens its detailed attendance history in RecordsActivity.
 */
public class SubjectsActivity extends BaseActivity {

    private TextView syncBadge, lastSyncedText, errorText;
    private ProgressBar syncSpinner;
    private LinearLayout errorCard, skeletonView, emptyCard, container;
    private boolean hasLocalData = false;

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
        setContentView(R.layout.activity_subjects);
        setTitle(R.string.subjects_title);
        attachBottomNav(R.id.nav_subjects);

        syncBadge = findViewById(R.id.sync_badge);
        syncSpinner = findViewById(R.id.sync_spinner);
        lastSyncedText = findViewById(R.id.last_synced_text);
        errorCard = findViewById(R.id.error_card);
        errorText = findViewById(R.id.error);
        skeletonView = findViewById(R.id.skeleton_view);
        emptyCard = findViewById(R.id.empty_card);
        container = findViewById(R.id.subjects_container);

        findViewById(R.id.retry_button).setOnClickListener(v -> triggerSync());
        applySyncState(syncBadge, lastSyncedText, syncSpinner, SyncState.OFFLINE, prefs().lastSyncAt());
        setSkeletonVisible(skeletonView, true);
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

    private void loadLocal(boolean syncRemote) {
        repo().loadDashboardLocal(snap -> {
            if (gone()) return;
            setSkeletonVisible(skeletonView, false);
            container.removeAllViews();

            List<SubjectAttendanceEntity> list = snap.subjects;
            double threshold = snap.profile != null && snap.profile.threshold > 0
                    ? snap.profile.threshold : 75.0;

            if (list == null || list.isEmpty()) {
                hasLocalData = false;
                show(emptyCard, true);
            } else {
                hasLocalData = true;
                show(emptyCard, false);
                show(errorCard, false);
                LayoutInflater inflater = LayoutInflater.from(this);
                for (SubjectAttendanceEntity s : list) {
                    View card = inflater.inflate(R.layout.item_subject_card, container, false);
                    bindSubjectCard(card, s, threshold);
                    container.addView(card);
                }
            }
            if (syncRemote) {
                triggerSync();
            }
        });
    }

    private void triggerSync() {
        repo().syncNow(null, (state, lastSyncedAt, authExpired) -> {
            if (gone()) return;
            if (authExpired) {
                handleSessionExpired();
                return;
            }
            applySyncState(syncBadge, lastSyncedText, syncSpinner, state, lastSyncedAt);
            if (state == SyncState.ONLINE) {
                show(errorCard, false);
                loadLocal(false);
            } else if (state == SyncState.OFFLINE && !hasLocalData) {
                show(emptyCard, false);
                errorText.setText(getString(R.string.initial_sync_body));
                show(errorCard, true);
            }
        });
    }
}
