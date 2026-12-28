package com.mitt.attendance;

import android.app.AlertDialog;
import android.content.Intent;
import android.os.Bundle;
import android.widget.Button;
import android.widget.ProgressBar;
import android.widget.RadioGroup;
import android.widget.TextView;

import com.mitt.attendance.data.SyncState;
import com.mitt.attendance.data.local.StudentProfileEntity;

/**
 * Screen 8: Profile & Settings screen.
 * Displays authenticated student info, offline cache statistics, last updated timestamp,
 * manual refresh, Light/Dark/System theme selection, online Change Password, and secure Logout.
 */
public class ProfileActivity extends BaseActivity {

    private TextView profileName, profileUsn, profileClass, profileEmail;
    private TextView syncBadge, lastSyncedText, offlineStatsText, syncFeedback;
    private ProgressBar syncSpinner;
    private Button manualSyncBtn, changePasswordBtn;
    private RadioGroup themeGroup;
    private boolean bindingTheme = false;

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
        setContentView(R.layout.activity_profile);
        setTitle(R.string.profile_title);
        attachBottomNav(R.id.nav_profile);

        profileName = findViewById(R.id.profile_name);
        profileUsn = findViewById(R.id.profile_usn);
        profileClass = findViewById(R.id.profile_class);
        profileEmail = findViewById(R.id.profile_email);
        syncBadge = findViewById(R.id.sync_badge);
        syncSpinner = findViewById(R.id.sync_spinner);
        lastSyncedText = findViewById(R.id.last_synced_text);
        offlineStatsText = findViewById(R.id.offline_stats_text);
        syncFeedback = findViewById(R.id.sync_feedback);
        manualSyncBtn = findViewById(R.id.manual_sync_button);
        changePasswordBtn = findViewById(R.id.change_password_button);
        themeGroup = findViewById(R.id.theme_group);

        bindThemeSelection();

        manualSyncBtn.setOnClickListener(v -> syncManually());
        changePasswordBtn.setOnClickListener(v -> {
            if (!repo().isNetworkConnected()) {
                toast(getString(R.string.change_pw_online_only));
                return;
            }
            startActivity(new Intent(this, ChangePasswordActivity.class));
        });
        findViewById(R.id.logout_button).setOnClickListener(v -> confirmLogout());

        loadProfileStats();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (prefs().token() == null) {
            goToLogin();
            return;
        }
        loadProfileStats();
    }

    private void bindThemeSelection() {
        bindingTheme = true;
        String cur = prefs().themeMode();
        if ("light".equals(cur)) themeGroup.check(R.id.theme_light);
        else if ("dark".equals(cur)) themeGroup.check(R.id.theme_dark);
        else themeGroup.check(R.id.theme_system);
        bindingTheme = false;

        themeGroup.setOnCheckedChangeListener((group, checkedId) -> {
            if (bindingTheme) return;
            String next = "system";
            if (checkedId == R.id.theme_light) next = "light";
            else if (checkedId == R.id.theme_dark) next = "dark";
            if (!next.equals(prefs().themeMode())) {
                prefs().setThemeMode(next);
                applyThemeMode(next);
            }
        });
    }

    private void loadProfileStats() {
        repo().loadProfileStatsLocal(snap -> {
            if (gone()) return;
            StudentProfileEntity p = snap.profile;
            String name = p != null && p.fullName != null && !p.fullName.isEmpty() ? p.fullName : prefs().fullName();
            String usn = p != null && !p.ownerUsn.isEmpty() ? p.ownerUsn : prefs().usn();
            profileName.setText(name == null || name.isEmpty() ? usn : name);
            profileUsn.setText(usn);
            if (p != null && p.department != null && !p.department.isEmpty()) {
                profileClass.setText(getString(R.string.class_line, p.department, p.semester, p.section));
                show(profileClass, true);
            } else {
                show(profileClass, false);
            }
            if (p != null && p.email != null && !p.email.isEmpty()) {
                profileEmail.setText(p.email);
                show(profileEmail, true);
            } else {
                show(profileEmail, false);
            }
            long syncTs = p != null ? Math.max(p.lastSyncedAt, prefs().lastSyncAt()) : prefs().lastSyncAt();
            applySyncState(syncBadge, lastSyncedText, syncSpinner, SyncState.OFFLINE, syncTs);
            offlineStatsText.setText(getString(R.string.offline_stats_fmt,
                    snap.subjectsCount, snap.historyCount, snap.notificationsCount, snap.pendingUploads));
        });
    }

    private void syncManually() {
        manualSyncBtn.setEnabled(false);
        show(syncFeedback, false);

        repo().syncNow(null, (state, lastSyncedAt, authExpired) -> {
            if (gone()) return;
            if (authExpired) {
                handleSessionExpired();
                return;
            }
            applySyncState(syncBadge, lastSyncedText, syncSpinner, state, lastSyncedAt);
            if (state != SyncState.SYNCING) {
                manualSyncBtn.setEnabled(true);
                syncFeedback.setText(state == SyncState.ONLINE
                        ? R.string.sync_completed_ok : R.string.sync_offline_kept);
                syncFeedback.setTextColor(getColor(
                        state == SyncState.ONLINE ? R.color.present : R.color.amber));
                show(syncFeedback, true);
                loadProfileStats();
            }
        });
    }

    private void confirmLogout() {
        new AlertDialog.Builder(this)
                .setTitle(R.string.logout_confirm_title)
                .setMessage(R.string.logout_confirm_body)
                .setPositiveButton(R.string.log_out, (d, which) -> logout())
                .setNegativeButton(R.string.cancel, null)
                .show();
    }
}
