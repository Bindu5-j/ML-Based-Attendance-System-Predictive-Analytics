package com.mitt.attendance;

import android.content.Intent;
import android.content.res.ColorStateList;
import android.os.Bundle;
import android.view.View;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;

import androidx.annotation.Nullable;
import androidx.appcompat.app.AppCompatActivity;
import androidx.appcompat.app.AppCompatDelegate;
import androidx.core.graphics.Insets;
import androidx.core.view.ViewCompat;
import androidx.core.view.WindowInsetsCompat;

import com.google.android.material.bottomnavigation.BottomNavigationView;
import com.mitt.attendance.data.local.SubjectAttendanceEntity;

/** Shared helpers for every screen: Material 3 theming, bottom nav, API access, and offline session security. */
public abstract class BaseActivity extends AppCompatActivity {

    public static void applyThemeMode(String mode) {
        if ("light".equals(mode)) {
            AppCompatDelegate.setDefaultNightMode(AppCompatDelegate.MODE_NIGHT_NO);
        } else if ("dark".equals(mode)) {
            AppCompatDelegate.setDefaultNightMode(AppCompatDelegate.MODE_NIGHT_YES);
        } else {
            AppCompatDelegate.setDefaultNightMode(AppCompatDelegate.MODE_NIGHT_FOLLOW_SYSTEM);
        }
    }

    @Override
    protected void onCreate(@Nullable Bundle savedInstanceState) {
        applyThemeMode(prefs().themeMode());
        super.onCreate(savedInstanceState);
    }

    protected void attachBottomNav(int selectedItemId) {
        BottomNavigationView nav = findViewById(R.id.bottom_nav);
        applySystemInsets(findViewById(R.id.top_header), nav);
        if (nav == null) return;
        nav.setSelectedItemId(selectedItemId);
        nav.setOnItemSelectedListener(item -> {
            int id = item.getItemId();
            if (id == selectedItemId) return true;
            Class<?> target = null;
            if (id == R.id.nav_home) target = MainActivity.class;
            else if (id == R.id.nav_subjects) target = SubjectsActivity.class;
            else if (id == R.id.nav_history) target = HistoryActivity.class;
            else if (id == R.id.nav_predictions) target = PredictionsActivity.class;
            else if (id == R.id.nav_profile) target = ProfileActivity.class;
            if (target != null) {
                Intent i = new Intent(this, target);
                i.addFlags(Intent.FLAG_ACTIVITY_REORDER_TO_FRONT | Intent.FLAG_ACTIVITY_SINGLE_TOP);
                startActivity(i);
                overridePendingTransition(0, 0);
            }
            return false;
        });
    }

    /**
     * Handles Android 15+ edge-to-edge system bars and display cutouts safely across all screens:
     * keeps top headers below the status bar / notch and keeps fixed bottom navigation above the
     * system gesture/navigation bar without overlapping scroll content.
     */
    protected void applySystemInsets(@Nullable View topHeader, @Nullable View bottomBar) {
        final int headerLeft = topHeader == null ? 0 : topHeader.getPaddingLeft();
        final int headerTop = topHeader == null ? 0 : topHeader.getPaddingTop();
        final int headerRight = topHeader == null ? 0 : topHeader.getPaddingRight();
        final int headerBottom = topHeader == null ? 0 : topHeader.getPaddingBottom();

        final View target = findViewById(android.R.id.content);
        if (target == null) return;
        final int navBottom = bottomBar == null ? 0 : bottomBar.getPaddingBottom();

        ViewCompat.setOnApplyWindowInsetsListener(target, (v, insets) -> {
            Insets sys = insets.getInsets(
                    WindowInsetsCompat.Type.systemBars() | WindowInsetsCompat.Type.displayCutout());
            if (topHeader != null) {
                topHeader.setPadding(
                        headerLeft + sys.left,
                        headerTop + sys.top,
                        headerRight + sys.right,
                        headerBottom);
            } else {
                v.setPadding(sys.left, sys.top, sys.right, bottomBar == null ? sys.bottom : 0);
            }
            if (bottomBar != null) {
                bottomBar.setPadding(
                        bottomBar.getPaddingLeft(),
                        bottomBar.getPaddingTop(),
                        bottomBar.getPaddingRight(),
                        navBottom + sys.bottom);
            } else if (topHeader != null) {
                v.setPadding(0, 0, 0, sys.bottom);
            }
            return insets;
        });
        ViewCompat.requestApplyInsets(target);
    }

    protected void bindSubjectCard(View card, SubjectAttendanceEntity s, double threshold) {
        ((TextView) card.findViewById(R.id.subj_code)).setText(s.code == null ? "" : s.code);
        ((TextView) card.findViewById(R.id.subj_name)).setText(s.name == null ? "" : s.name);

        TextView facultyView = card.findViewById(R.id.subj_faculty);
        if (facultyView != null) {
            if (s.facultyName != null && !s.facultyName.trim().isEmpty()) {
                facultyView.setText(getString(R.string.faculty_prefix_fmt, s.facultyName));
                facultyView.setVisibility(View.VISIBLE);
            } else {
                facultyView.setVisibility(View.GONE);
            }
        }

        styleTableStatus(card.findViewById(R.id.subj_status), s.percent, threshold, s.riskLevel);

        TextView pctView = card.findViewById(R.id.subj_percent);
        pctView.setText(Format.percent(s.percent));
        boolean low = s.percent != null && s.percent < threshold;
        pctView.setTextColor(getColor(low ? R.color.margin_red
                : s.percent != null ? R.color.present : R.color.muted));

        ProgressBar bar = card.findViewById(R.id.subj_progress);
        bar.setProgress(s.percent == null ? 0 : (int) Math.min(100, Math.max(0, Math.round(s.percent))));
        bar.setProgressTintList(ColorStateList.valueOf(getColor(
                low ? R.color.margin_red : "medium".equals(s.riskLevel) ? R.color.amber : R.color.present)));

        String counts = s.excused > 0
                ? getString(R.string.subj_counts_excused_fmt, s.present, s.absent, s.excused, s.held)
                : getString(R.string.subj_counts_fmt, s.present, s.absent, s.held);
        ((TextView) card.findViewById(R.id.subj_counts)).setText(counts);
        ((TextView) card.findViewById(R.id.subj_advice)).setText(
                Format.advice(s.percent, threshold, s.classesNeeded, s.canMiss, s.riskLevel));

        card.setOnClickListener(v -> openSubjectDetail(s));
    }

    protected void openSubjectDetail(SubjectAttendanceEntity s) {
        if (s == null) return;
        Intent i = new Intent(this, SubjectDetailActivity.class);
        i.putExtra(SubjectDetailActivity.EXTRA_SUBJECT_ID, s.subjectId);
        i.putExtra(SubjectDetailActivity.EXTRA_SUBJECT_CODE, s.code);
        i.putExtra(SubjectDetailActivity.EXTRA_SUBJECT_NAME, s.name);
        startActivity(i);
    }

    private Prefs cachedPrefs;

    protected Prefs prefs() {
        if (cachedPrefs == null) {
            cachedPrefs = new Prefs(this);
        }
        return cachedPrefs;
    }

    protected com.mitt.attendance.data.AttendanceRepository repo() {
        return com.mitt.attendance.data.AttendanceRepository.getInstance(this);
    }

    protected ApiClient api() {
        Prefs p = prefs();
        return new ApiClient(p.serverUrl(), p.token());
    }

    /** True if the screen has gone away, so a late network reply must not touch the UI. */
    protected boolean gone() {
        return isFinishing() || isDestroyed();
    }

    protected void toast(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }

    protected void handleSessionExpired() {
        if (gone()) return;
        Notices.cancel(this);
        repo().clearSessionAndUserData(() -> {
            if (gone()) return;
            toast(getString(R.string.session_expired_reauth));
            goToLogin();
        });
    }

    /** Shows an error in the given TextView (or a toast), and sends the user to login if the token expired. */
    protected void showError(ApiClient.ApiException e, TextView target) {
        if (gone()) return;
        if (e.status == 401 && prefs().token() != null) {
            handleSessionExpired();
            return;
        }
        if (target != null) {
            target.setText(e.getMessage());
            target.setVisibility(View.VISIBLE);
        } else {
            toast(e.getMessage());
        }
    }

    protected void goToLogin() {
        Intent i = new Intent(this, LoginActivity.class);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
        startActivity(i);
        finish();
    }

    protected void logout() {
        Notices.cancel(this);
        repo().clearSessionAndUserData(() -> {
            if (!gone()) goToLogin();
        });
    }

    /** Green / Yellow / Red pill: light fill, dark text and a coloured dot, so colour is never the only cue. */
    protected void styleRisk(TextView badge, String risk) {
        String light = Format.trafficLight(risk);
        int dot, bg, fg;
        switch (light) {
            case "green": dot = R.color.risk_green; bg = R.color.risk_green_bg; fg = R.color.risk_green_text; break;
            case "yellow": dot = R.color.risk_yellow; bg = R.color.risk_yellow_bg; fg = R.color.risk_yellow_text; break;
            case "red": dot = R.color.risk_red; bg = R.color.risk_red_bg; fg = R.color.risk_red_text; break;
            default: dot = R.color.risk_grey; bg = R.color.risk_grey_bg; fg = R.color.risk_grey_text;
        }
        android.text.SpannableString text = new android.text.SpannableString("● " + Format.trafficText(risk));
        text.setSpan(new android.text.style.ForegroundColorSpan(getColor(dot)), 0, 1, 0);
        badge.setText(text);
        badge.setTextColor(getColor(fg));
        android.graphics.drawable.Drawable d = badge.getBackground();
        if (d instanceof android.graphics.drawable.GradientDrawable) {
            ((android.graphics.drawable.GradientDrawable) d.mutate()).setColor(getColor(bg));
        }
    }

    /** A plain text line added to a container (used by the screens that build their content in code). */
    protected TextView addText(android.widget.LinearLayout parent, CharSequence text, int colorRes, float sp, boolean bold) {
        TextView t = new TextView(this);
        t.setText(text);
        t.setTextColor(getColor(colorRes));
        t.setTextSize(sp);
        if (bold) t.setTypeface(t.getTypeface(), android.graphics.Typeface.BOLD);
        parent.addView(t);
        return t;
    }

    /** A white register-style section with a heading, added to a container. Returns the section. */
    protected android.widget.LinearLayout addSection(android.widget.LinearLayout parent, String heading) {
        android.widget.LinearLayout s = new android.widget.LinearLayout(this);
        s.setOrientation(android.widget.LinearLayout.VERTICAL);
        s.setBackgroundResource(R.drawable.section_background);
        int pad = (int) (16 * getResources().getDisplayMetrics().density);
        s.setPadding(pad, pad, pad, pad);
        android.widget.LinearLayout.LayoutParams lp = new android.widget.LinearLayout.LayoutParams(
                android.widget.LinearLayout.LayoutParams.MATCH_PARENT, android.widget.LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = pad;
        parent.addView(s, lp);
        TextView h = addText(s, heading, R.color.ink, 18, true);
        h.setPadding(0, 0, 0, pad / 2);
        return s;
    }

    protected static void show(View v, boolean visible) {
        if (v != null) v.setVisibility(visible ? View.VISIBLE : View.GONE);
    }

    protected void styleTableStatus(TextView badge, Double percent, double threshold, String risk) {
        String label = Format.subjectStatusLabel(percent, threshold, risk);
        int bg, fg;
        switch (label) {
            case "Good":
                bg = R.color.risk_green_bg;
                fg = R.color.risk_green_text;
                break;
            case "Attention":
                bg = R.color.risk_yellow_bg;
                fg = R.color.risk_yellow_text;
                break;
            case "Shortage":
            case "Critical":
                bg = R.color.risk_red_bg;
                fg = R.color.risk_red_text;
                break;
            default:
                bg = R.color.risk_grey_bg;
                fg = R.color.risk_grey_text;
                break;
        }
        badge.setText(label);
        badge.setTextColor(getColor(fg));
        android.graphics.drawable.Drawable d = badge.getBackground();
        if (d instanceof android.graphics.drawable.GradientDrawable) {
            ((android.graphics.drawable.GradientDrawable) d.mutate()).setColor(getColor(bg));
        }
    }

    protected void stylePill(TextView badge, String label, int bgRes, int fgRes) {
        if (badge == null) return;
        badge.setText(label);
        badge.setTextColor(getColor(fgRes));
        android.graphics.drawable.Drawable d = badge.getBackground();
        if (d instanceof android.graphics.drawable.GradientDrawable) {
            ((android.graphics.drawable.GradientDrawable) d.mutate()).setColor(getColor(bgRes));
        }
    }

    protected void applySyncState(TextView badge, TextView lastSynced, View spinner,
                                  com.mitt.attendance.data.SyncState state, long lastSyncedAt) {
        if (badge != null) {
            if (state == com.mitt.attendance.data.SyncState.ONLINE) {
                stylePill(badge, getString(R.string.sync_online), R.color.risk_green_bg, R.color.risk_green_text);
            } else if (state == com.mitt.attendance.data.SyncState.SYNCING) {
                stylePill(badge, getString(R.string.sync_syncing), R.color.action_soft, R.color.action);
            } else {
                stylePill(badge, getString(R.string.sync_offline), R.color.risk_grey_bg, R.color.risk_grey_text);
            }
        }
        if (spinner != null) {
            spinner.setVisibility(state == com.mitt.attendance.data.SyncState.SYNCING ? View.VISIBLE : View.GONE);
        }
        if (lastSynced != null) {
            lastSynced.setText(getString(R.string.last_synced_fmt, Format.syncTimestamp(lastSyncedAt)));
        }
    }

    protected void setSkeletonVisible(View skeleton, boolean visible) {
        if (skeleton == null) return;
        if (visible) {
            skeleton.setVisibility(View.VISIBLE);
            Object tag = skeleton.getTag();
            if (!(tag instanceof android.animation.ObjectAnimator)) {
                android.animation.ObjectAnimator pulse = android.animation.ObjectAnimator.ofFloat(skeleton, "alpha", 0.5f, 1.0f);
                pulse.setDuration(750);
                pulse.setRepeatMode(android.animation.ValueAnimator.REVERSE);
                pulse.setRepeatCount(android.animation.ValueAnimator.INFINITE);
                skeleton.setTag(pulse);
                pulse.start();
            } else {
                android.animation.ObjectAnimator pulse = (android.animation.ObjectAnimator) tag;
                if (!pulse.isRunning()) pulse.start();
            }
        } else {
            Object tag = skeleton.getTag();
            if (tag instanceof android.animation.ObjectAnimator) {
                ((android.animation.ObjectAnimator) tag).cancel();
            }
            skeleton.setAlpha(1.0f);
            skeleton.setVisibility(View.GONE);
        }
    }

    /** JSON number that may be null -> Double or null. */
    protected static Double optDouble(org.json.JSONObject o, String key) {
        return o.isNull(key) ? null : o.optDouble(key);
    }

    protected static Integer optInt(org.json.JSONObject o, String key) {
        return o.isNull(key) ? null : o.optInt(key);
    }
}
