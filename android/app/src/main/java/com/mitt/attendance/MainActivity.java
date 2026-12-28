package com.mitt.attendance;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.res.ColorStateList;
import android.os.Build;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.PopupMenu;
import android.widget.ProgressBar;
import android.widget.TextView;

import com.mitt.attendance.data.AttendanceRepository;
import com.mitt.attendance.data.AttendanceSyncWorker;
import com.mitt.attendance.data.SyncState;
import com.mitt.attendance.data.local.StudentProfileEntity;
import com.mitt.attendance.data.local.SubjectAttendanceEntity;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.List;
import java.util.Locale;

/**
 * Offline-first student home dashboard:
 * Room local database is the immediate primary source for display, while FastAPI synchronizes
 * updates silently in the background whenever the server is reachable.
 */
public class MainActivity extends BaseActivity {

    private static final int REQUEST_NOTIFICATIONS = 31;

    private TextView greeting, usnText, classLine, unreadBadge;
    private TextView syncBadge, lastSyncedText, pendingSyncText;
    private TextView overallPercent, overallDetail, countsText, riskText, adviceText, error,
            pendingText, expectedText, chanceText, subjectsEmpty;
    private TextView kpiConducted, kpiPresent, kpiAbsent, kpiExcused, subjectAnalyticsSub;
    private TextView notificationsTitleText, notificationsSubText;
    private ProgressBar overallProgress, syncSpinner;
    private SubjectBarChartView subjectBarChart;
    private LinearLayout subjectList, subjectCardsSection, patternList, errorCard, initialSyncCard, skeletonView, dashboardContent;
    private boolean hasLocalData = false;

    private final BroadcastReceiver syncReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (gone()) return;
            loadLocalThenSync(false);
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
        setContentView(R.layout.activity_main);
        attachBottomNav(R.id.nav_home);
        greeting = findViewById(R.id.greeting);
        usnText = findViewById(R.id.usn_text);
        classLine = findViewById(R.id.class_line);
        unreadBadge = findViewById(R.id.unread_badge);

        syncBadge = findViewById(R.id.sync_badge);
        syncSpinner = findViewById(R.id.sync_spinner);
        lastSyncedText = findViewById(R.id.last_synced_text);
        pendingSyncText = findViewById(R.id.pending_sync_text);

        overallPercent = findViewById(R.id.overall_percent);
        overallDetail = findViewById(R.id.overall_detail);
        overallProgress = findViewById(R.id.overall_progress);
        countsText = findViewById(R.id.counts_text);
        riskText = findViewById(R.id.risk_text);
        adviceText = findViewById(R.id.advice_text);
        pendingText = findViewById(R.id.pending_text);
        expectedText = findViewById(R.id.expected_text);
        chanceText = findViewById(R.id.chance_text);

        kpiConducted = findViewById(R.id.kpi_conducted);
        kpiPresent = findViewById(R.id.kpi_present);
        kpiAbsent = findViewById(R.id.kpi_absent);
        kpiExcused = findViewById(R.id.kpi_excused);

        patternList = findViewById(R.id.pattern_list);
        subjectAnalyticsSub = findViewById(R.id.subject_analytics_sub);
        subjectBarChart = findViewById(R.id.subject_bar_chart);
        subjectBarChart.setOnSubjectClickListener(this::openSubjectDetail);
        subjectList = findViewById(R.id.subject_list);
        subjectCardsSection = findViewById(R.id.subject_cards_section);
        subjectsEmpty = findViewById(R.id.subjects_empty);
        errorCard = findViewById(R.id.error_card);
        error = findViewById(R.id.error);
        initialSyncCard = findViewById(R.id.initial_sync_card);
        skeletonView = findViewById(R.id.skeleton_view);
        dashboardContent = findViewById(R.id.dashboard_content);
        notificationsTitleText = findViewById(R.id.notifications_title_text);
        notificationsSubText = findViewById(R.id.notifications_sub_text);

        String name = prefs().fullName();
        String usn = prefs().usn();
        greeting.setText(name == null || name.isEmpty() ? usn : name);
        usnText.setText(usn);

        View.OnClickListener openNotifications = v -> startActivity(new Intent(this, NotificationsActivity.class));
        findViewById(R.id.header_bell_box).setOnClickListener(openNotifications);
        findViewById(R.id.notifications_button).setOnClickListener(openNotifications);
        findViewById(R.id.predictions_button).setOnClickListener(v -> startActivity(new Intent(this, PredictionsActivity.class)));
        findViewById(R.id.predictions_card).setOnClickListener(v -> startActivity(new Intent(this, PredictionsActivity.class)));
        findViewById(R.id.history_button).setOnClickListener(v -> startActivity(new Intent(this, HistoryActivity.class)));
        findViewById(R.id.records_button).setOnClickListener(v -> startActivity(new Intent(this, RecordsActivity.class)));
        findViewById(R.id.absent_button).setOnClickListener(v -> {
            Intent i = new Intent(this, RecordsActivity.class);
            i.putExtra(RecordsActivity.EXTRA_ONLY_ABSENT, true);
            startActivity(i);
        });
        findViewById(R.id.requests_button).setOnClickListener(v -> startActivity(new Intent(this, RequestsActivity.class)));
        findViewById(R.id.leave_button).setOnClickListener(v -> startActivity(new Intent(this, LeaveActivity.class)));
        findViewById(R.id.leaves_button).setOnClickListener(v -> startActivity(new Intent(this, LeavesActivity.class)));

        View.OnClickListener manualRetry = v -> loadLocalThenSync(true);
        findViewById(R.id.retry_button).setOnClickListener(manualRetry);
        findViewById(R.id.initial_sync_retry).setOnClickListener(manualRetry);
        findViewById(R.id.header_refresh_btn).setOnClickListener(manualRetry);
        findViewById(R.id.header_more_btn).setOnClickListener(this::showHeaderMenu);

        Notices.createChannels(this);
        Notices.schedule(this);
        AttendanceSyncWorker.schedulePeriodic(this);
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, REQUEST_NOTIFICATIONS);
        }

        applySyncState(syncBadge, lastSyncedText, syncSpinner, SyncState.OFFLINE, prefs().lastSyncAt());
        show(dashboardContent, false);
        setSkeletonVisible(skeletonView, true);
        loadLocalThenSync(true);
    }

    @Override
    protected void onStart() {
        super.onStart();
        IntentFilter filter = new IntentFilter(AttendanceSyncWorker.ACTION_SYNC_COMPLETED);
        if (Build.VERSION.SDK_INT >= 33) {
            registerReceiver(syncReceiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(syncReceiver, filter);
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
        loadLocalThenSync(true);
    }

    private void loadLocalThenSync(boolean triggerSync) {
        repo().loadDashboardLocal(snap -> {
            if (gone()) return;
            renderSnapshot(snap);
            if (triggerSync) {
                triggerBackgroundSync();
            }
        });
    }

    private void triggerBackgroundSync() {
        repo().syncNow(null, (state, lastSyncedAt, authExpired) -> {
            if (gone()) return;
            if (authExpired) {
                handleSessionExpired();
                return;
            }
            applySyncState(syncBadge, lastSyncedText, syncSpinner, state, lastSyncedAt);
            if (state == SyncState.ONLINE) {
                show(errorCard, false);
                show(initialSyncCard, false);
                repo().loadDashboardLocal(snap -> {
                    if (!gone()) renderSnapshot(snap);
                });
            } else if (state == SyncState.OFFLINE && !hasLocalData) {
                setSkeletonVisible(skeletonView, false);
                show(dashboardContent, false);
                show(initialSyncCard, true);
                show(errorCard, false);
            }
        });
    }

    private void renderSnapshot(AttendanceRepository.DashboardSnapshot snap) {
        renderUnread(snap.unreadNotifications);
        if (snap.pendingLocalUploads > 0) {
            pendingSyncText.setText(getString(R.string.pending_uploads_fmt, snap.pendingLocalUploads));
            show(pendingSyncText, true);
        } else {
            show(pendingSyncText, false);
        }

        StudentProfileEntity p = snap.profile;
        if (p == null) {
            hasLocalData = false;
            setSkeletonVisible(skeletonView, false);
            show(dashboardContent, false);
            show(errorCard, false);
            show(initialSyncCard, !repo().isNetworkConnected());
            return;
        }

        hasLocalData = true;
        setSkeletonVisible(skeletonView, false);
        show(initialSyncCard, false);
        show(errorCard, false);
        show(dashboardContent, true);
        applySyncState(syncBadge, lastSyncedText, syncSpinner,
                SyncState.OFFLINE, Math.max(p.lastSyncedAt, prefs().lastSyncAt()));

        double threshold = p.threshold > 0 ? p.threshold : 75;
        String thr = String.format(Locale.US, "%.0f", threshold);
        if (p.fullName != null && !p.fullName.isEmpty()) greeting.setText(p.fullName);
        if (!p.ownerUsn.isEmpty()) usnText.setText(p.ownerUsn);
        if (p.department != null && !p.department.isEmpty()) {
            classLine.setText(getString(R.string.class_line, p.department, p.semester, p.section));
        }

        Double pct = p.overallPercent;
        overallPercent.setText(Format.percent(pct));
        boolean below = pct != null && pct < threshold;
        overallPercent.setTextColor(getColor(below ? R.color.margin_red : pct != null ? R.color.present : R.color.ink));
        overallProgress.setProgress(pct == null ? 0 : (int) Math.min(100, Math.max(0, Math.round(pct))));
        overallProgress.setProgressTintList(ColorStateList.valueOf(
                getColor(below ? R.color.margin_red : R.color.present)));
        overallDetail.setText(getString(R.string.overall_detail, p.overallAttended, p.overallHeld, thr));

        int present = 0, absent = 0, excused = 0, attentionCount = 0;
        List<SubjectAttendanceEntity> subjects = snap.subjects;
        for (int i = 0; subjects != null && i < subjects.size(); i++) {
            SubjectAttendanceEntity s = subjects.get(i);
            present += s.present;
            absent += s.absent;
            excused += s.excused;
            String sr = s.riskLevel;
            Double sp = s.percent;
            if ("critical".equals(sr) || "high".equals(sr) || "medium".equals(sr) || (sp != null && sp < threshold)) {
                attentionCount++;
            }
        }
        kpiConducted.setText(String.valueOf(p.overallHeld));
        kpiPresent.setText(String.valueOf(p.overallPresent));
        kpiAbsent.setText(String.valueOf(p.overallAbsent));
        kpiExcused.setText(String.valueOf(p.overallExcused));

        countsText.setText(getString(R.string.threshold_focus_fmt, thr, attentionCount));
        countsText.setTextColor(getColor(attentionCount > 0 ? R.color.amber : R.color.present));
        String risk = p.overallRiskLevel == null ? "unknown" : p.overallRiskLevel;
        styleRisk(riskText, risk);
        adviceText.setText(Format.advice(pct, threshold, p.overallClassesNeeded, p.overallCanMiss, risk));

        int pending = p.pendingRequests;
        show(pendingText, pending > 0);
        if (pending > 0) {
            pendingText.setText(getResources().getQuantityString(R.plurals.pending_requests, pending, pending));
        }

        // Predictive analytics summary (from Room snapshot)
        String expected = Format.expected(p.overallProjectedPercent, p.overallMlPredictedPercent);
        if (p.modelSynthetic && p.overallMlPredictedPercent != null) {
            expected += " " + getString(R.string.demo_model_note);
        }
        expectedText.setText(expected);
        Double prob = p.overallShortageProb;
        show(chanceText, prob != null);
        if (prob != null) {
            chanceText.setText(getString(R.string.shortage_chance, thr, (int) Math.round(prob * 100)));
        }

        patternList.removeAllViews();
        JSONArray findings = parseFindings(p.patternsJson);
        if (findings == null || findings.length() == 0) {
            addText(patternList, getString(R.string.no_patterns), R.color.muted, 13, false);
        } else {
            for (int i = 0; i < findings.length(); i++) {
                JSONObject f = findings.optJSONObject(i);
                if (f == null) continue;
                addText(patternList, f.optString("title"), "strong".equals(f.optString("strength"))
                        ? R.color.margin_red : R.color.amber, 14, true);
                addText(patternList, f.optString("detail"), R.color.muted, 13, false);
            }
        }

        // Subject-Wise Attendance Analytics Bar Chart + Subject Cards
        subjectAnalyticsSub.setText(getString(R.string.subject_analytics_sub, thr));
        subjectList.removeAllViews();
        if (subjects == null || subjects.isEmpty()) {
            show(subjectBarChart, false);
            show(subjectCardsSection, false);
            show(subjectsEmpty, true);
            return;
        }
        show(subjectBarChart, true);
        show(subjectCardsSection, true);
        show(subjectsEmpty, false);
        subjectBarChart.setSubjects(subjects, threshold);

        LayoutInflater inflater = LayoutInflater.from(this);
        for (int i = 0; i < subjects.size(); i++) {
            SubjectAttendanceEntity s = subjects.get(i);
            View card = inflater.inflate(R.layout.item_subject_card, subjectList, false);
            bindSubjectCard(card, s, threshold);
            subjectList.addView(card);
        }
    }

    private static JSONArray parseFindings(String patternsJson) {
        if (patternsJson == null || patternsJson.isEmpty()) return null;
        try {
            return new JSONObject(patternsJson).optJSONArray("findings");
        } catch (Exception e) {
            return null;
        }
    }

    private void renderUnread(int n) {
        show(unreadBadge, n > 0);
        if (n > 0) {
            unreadBadge.setText(n > 99 ? "99+" : String.valueOf(n));
            notificationsTitleText.setText(getString(R.string.notifications_unread, n));
            notificationsSubText.setTextColor(getColor(R.color.margin_red));
        } else {
            notificationsTitleText.setText(R.string.notifications_button);
            notificationsSubText.setTextColor(getColor(R.color.muted));
        }
    }

    private void showHeaderMenu(View anchor) {
        PopupMenu popup = new PopupMenu(this, anchor);
        popup.getMenuInflater().inflate(R.menu.main_menu, popup.getMenu());
        popup.setOnMenuItemClickListener(item -> {
            int id = item.getItemId();
            if (id == R.id.action_refresh) {
                loadLocalThenSync(true);
                return true;
            } else if (id == R.id.action_profile) {
                startActivity(new Intent(this, ProfileActivity.class));
                return true;
            } else if (id == R.id.action_change_password) {
                startActivity(new Intent(this, ChangePasswordActivity.class));
                return true;
            } else if (id == R.id.action_logout) {
                logout();
                return true;
            }
            return false;
        });
        popup.show();
    }
}
