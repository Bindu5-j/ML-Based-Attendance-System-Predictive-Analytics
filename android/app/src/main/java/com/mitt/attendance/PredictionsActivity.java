package com.mitt.attendance;

import android.os.Bundle;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import com.mitt.attendance.data.AttendanceRepository;
import com.mitt.attendance.data.SyncState;
import com.mitt.attendance.data.local.AttendanceHistoryEntity;
import com.mitt.attendance.data.local.PredictionSnapshotEntity;
import com.mitt.attendance.data.local.StudentProfileEntity;
import com.mitt.attendance.data.local.SubjectAttendanceEntity;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Offline-first Predictive Analytics screen:
 * Displays previously synced ML & baseline predictions, shortage probabilities, subject charts,
 * and weekday absence patterns directly from Room with timestamp labeling.
 */
public class PredictionsActivity extends BaseActivity {

    private LinearLayout content, refreshBanner, errorCard, skeletonView;
    private TextView error;
    private boolean hasLocalData = false;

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
        setContentView(R.layout.activity_predictions);
        setTitle(R.string.predictions_title);
        attachBottomNav(R.id.nav_predictions);
        content = findViewById(R.id.content);
        refreshBanner = findViewById(R.id.refresh_banner);
        errorCard = findViewById(R.id.error_card);
        error = findViewById(R.id.error);
        skeletonView = findViewById(R.id.skeleton_view);

        findViewById(R.id.retry_button).setOnClickListener(v -> triggerSync());
        setSkeletonVisible(skeletonView, true);
        loadLocal(true);
    }

    private void loadLocal(boolean syncRemote) {
        repo().loadAnalyticsLocal(snap -> {
            if (gone()) return;
            setSkeletonVisible(skeletonView, false);
            renderSnapshot(snap);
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
            show(refreshBanner, state == SyncState.SYNCING && hasLocalData);
            if (state == SyncState.ONLINE) {
                show(errorCard, false);
                loadLocal(false);
            } else if (state == SyncState.OFFLINE && !hasLocalData) {
                error.setText(getString(R.string.initial_sync_body));
                show(errorCard, true);
            }
        });
    }

    private static float toFloat(Double v) {
        return v == null ? Float.NaN : v.floatValue();
    }

    private void renderSnapshot(AttendanceRepository.AnalyticsSnapshot analyticsSnap) {
        content.removeAllViews();
        AttendanceRepository.DashboardSnapshot snap = analyticsSnap.dashboard;
        PredictionSnapshotEntity pred = snap.prediction;
        StudentProfileEntity prof = snap.profile;
        if (pred == null && prof == null) {
            hasLocalData = false;
            return;
        }
        hasLocalData = true;
        show(errorCard, false);

        double threshold = pred != null && pred.threshold > 0
                ? pred.threshold
                : (prof != null && prof.threshold > 0 ? prof.threshold : 75);
        String thr = String.format(Locale.US, "%.0f", threshold);

        Double currentPct = pred != null ? pred.currentPercent : prof.overallPercent;
        Double bestPct = pred != null ? pred.maxPossiblePercent : prof.overallMaxPossiblePercent;
        Double projectedPct = pred != null ? pred.projectedPercent : prof.overallProjectedPercent;
        Double mlPct = pred != null ? pred.mlPredictedPercent : prof.overallMlPredictedPercent;
        Double prob = pred != null ? pred.shortageProbability : prof.overallShortageProb;
        Integer classesNeeded = pred != null ? pred.classesNeeded : prof.overallClassesNeeded;
        Integer canMiss = pred != null ? pred.canMiss : prof.overallCanMiss;
        String risk = pred != null ? pred.riskLevel : prof.overallRiskLevel;
        boolean demo = pred != null ? pred.modelSynthetic : prof.modelSynthetic;
        long generatedAt = pred != null ? pred.generatedAt : prof.lastSyncedAt;
        String patternsJson = pred != null ? pred.patternsJson : prof.patternsJson;

        int p = (int) (10 * getResources().getDisplayMetrics().density);

        // 1. Overall Trend Chart (Verified Closed Attendance Only)
        LinearLayout trendSection = addSection(content, getString(R.string.overall_trend_heading));
        addText(trendSection, getString(R.string.overall_trend_sub), R.color.muted, 12, false)
                .setPadding(0, 0, 0, p / 2);
        List<AttendanceHistoryEntity> asc = analyticsSnap.closedHistoryAsc == null
                ? new ArrayList<>() : analyticsSnap.closedHistoryAsc;
        boolean excusedAsPresent = prof != null && prof.overallExcused > 0
                && prof.overallAttended > prof.overallPresent;
        List<String> trendDates = new ArrayList<>(asc.size());
        List<String> trendStatuses = new ArrayList<>(asc.size());
        for (AttendanceHistoryEntity h : asc) {
            trendDates.add(h.sessionDate);
            trendStatuses.add(h.status);
        }
        TrendLineChartView trendChart = new TrendLineChartView(this);
        trendChart.setData(
                Format.buildCumulativeTrend(trendDates, trendStatuses, excusedAsPresent),
                threshold,
                getString(R.string.trend_empty_state));
        trendSection.addView(trendChart);

        // 2. Attendance Distribution (Verified Attendance Breakdown)
        int presentCnt = prof != null ? prof.overallPresent : 0;
        int absentCnt = prof != null ? prof.overallAbsent : 0;
        int excusedCnt = prof != null ? prof.overallExcused : 0;
        int totalRecorded = presentCnt + absentCnt + excusedCnt;
        if (totalRecorded > 0) {
            LinearLayout dist = addSection(content, getString(R.string.distribution_heading));
            addText(dist, getString(R.string.distribution_note, totalRecorded), R.color.muted, 12, false)
                    .setPadding(0, 0, 0, p);

            // Stacked distribution bar using weighted segments
            LinearLayout bar = new LinearLayout(this);
            bar.setOrientation(LinearLayout.HORIZONTAL);
            int barH = (int) (14 * getResources().getDisplayMetrics().density);
            LinearLayout.LayoutParams barLp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT, barH);
            bar.setLayoutParams(barLp);
            addSegment(bar, presentCnt, R.color.risk_green);
            addSegment(bar, absentCnt, R.color.risk_red);
            addSegment(bar, excusedCnt, R.color.action);
            dist.addView(bar);

            String breakdown = String.format(Locale.US,
                    "Present: %d (%.0f%%) · Absent: %d (%.0f%%) · Excused: %d (%.0f%%)",
                    presentCnt, (presentCnt * 100.0) / totalRecorded,
                    absentCnt, (absentCnt * 100.0) / totalRecorded,
                    excusedCnt, (excusedCnt * 100.0) / totalRecorded);
            addText(dist, breakdown, R.color.ink, 13, true).setPadding(0, p, 0, 0);
        }

        // 3. ML & Statistical Forecast Card (Distinct from Actual Attendance)
        LinearLayout overall = addSection(content, getString(R.string.expected_heading));
        if (generatedAt > 0L) {
            addText(overall, getString(R.string.offline_prediction_note, Format.syncTimestamp(generatedAt)),
                    R.color.muted, 12, false).setPadding(0, 0, 0, p / 2);
        }
        addText(overall, getString(R.string.analytics_ml_note), R.color.muted, 12, false)
                .setPadding(0, 0, 0, p);

        TextView badge = new TextView(this);
        badge.setBackgroundResource(R.drawable.badge);
        badge.setPadding(p, p / 3, p, p / 3);
        badge.setTypeface(badge.getTypeface(), android.graphics.Typeface.BOLD);
        overall.addView(badge, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT,
                LinearLayout.LayoutParams.WRAP_CONTENT));
        styleRisk(badge, risk == null ? "unknown" : risk);

        addText(overall, "Actual recorded: " + Format.percent(currentPct)
                        + " · Best possible: " + Format.percent(bestPct),
                R.color.ink, 15, true).setPadding(0, p, 0, 0);

        String expected = Format.expected(projectedPct, mlPct);
        if (demo && mlPct != null) expected += " " + getString(R.string.demo_model_note);
        addText(overall, expected, R.color.ink, 15, false).setPadding(0, p / 2, 0, 0);

        if (prob != null) {
            addText(overall, getString(R.string.shortage_chance, thr, (int) Math.round(prob * 100)),
                    R.color.amber, 14, true).setPadding(0, p / 2, 0, 0);
        }

        addText(overall, Format.advice(currentPct, threshold, classesNeeded, canMiss, risk),
                R.color.ink, 14, true).setPadding(0, p / 2, 0, 0);

        addText(overall, getString(R.string.predictions_intro), R.color.muted, 12, false)
                .setPadding(0, p / 2, 0, 0);

        // 4. Subject-Wise Comparison Chart + Interactive Cards
        List<SubjectAttendanceEntity> subjects = snap.subjects;
        int n = subjects == null ? 0 : subjects.size();
        if (n > 0) {
            LinearLayout horizSection = addSection(content, getString(R.string.subject_analytics_heading));
            addText(horizSection, getString(R.string.subject_analytics_sub, thr), R.color.muted, 12, false)
                    .setPadding(0, 0, 0, p / 2);
            SubjectBarChartView subjBars = new SubjectBarChartView(this);
            subjBars.setSubjects(subjects, threshold);
            subjBars.setOnSubjectClickListener(this::openSubjectDetail);
            horizSection.addView(subjBars);

            boolean ml = false;
            for (int i = 0; i < n; i++) {
                if (subjects.get(i).mlPredictedPercent != null) ml = true;
            }
            int series = ml ? 3 : 2;
            String[] labels = new String[n];
            float[][] values = new float[series][n];
            for (int i = 0; i < n; i++) {
                SubjectAttendanceEntity s = subjects.get(i);
                labels[i] = s.code == null ? "" : s.code;
                values[0][i] = toFloat(s.percent);
                values[1][i] = toFloat(s.projectedPercent);
                if (ml) values[2][i] = toFloat(s.mlPredictedPercent);
            }
            int[] colors = ml
                    ? new int[]{getColor(R.color.series_blue), getColor(R.color.series_orange), getColor(R.color.series_aqua)}
                    : new int[]{getColor(R.color.series_blue), getColor(R.color.series_orange)};
            String[] names = ml
                    ? new String[]{getString(R.string.series_now), getString(R.string.series_expected), getString(R.string.series_ml)}
                    : new String[]{getString(R.string.series_now), getString(R.string.series_expected)};
            LinearLayout graph = addSection(content, getString(R.string.subject_graph_heading));
            addText(graph, getString(R.string.subject_graph_note, thr), R.color.muted, 13, false);
            BarChartView chart = new BarChartView(this);
            chart.setData(labels, values, colors, names, 100f, (float) threshold, "%");
            graph.addView(chart);

            for (int i = 0; i < n; i++) {
                SubjectAttendanceEntity s = subjects.get(i);
                LinearLayout box = new LinearLayout(this);
                box.setOrientation(LinearLayout.VERTICAL);
                box.setBackgroundResource(R.drawable.kpi_box);
                box.setPadding(p, p, p, p);
                box.setClickable(true);
                box.setFocusable(true);
                box.setOnClickListener(v -> openSubjectDetail(s));
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
                lp.topMargin = p;
                box.setLayoutParams(lp);

                addText(box, (s.code == null ? "" : s.code) + " · " + (s.name == null ? "" : s.name),
                        R.color.ink, 14, true);
                TextView b = new TextView(this);
                b.setBackgroundResource(R.drawable.badge);
                b.setPadding(p, 3, p, 3);
                b.setTextSize(12);
                LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
                blp.topMargin = p / 2;
                blp.bottomMargin = p / 2;
                box.addView(b, blp);
                styleRisk(b, s.riskLevel == null ? "unknown" : s.riskLevel);

                String line = s.mlPredictedPercent == null
                        ? getString(R.string.subject_prediction, Format.percent(s.percent),
                        Format.percent(s.projectedPercent))
                        : getString(R.string.subject_prediction_ml, Format.percent(s.percent),
                        Format.percent(s.projectedPercent),
                        Format.percent(s.mlPredictedPercent));
                addText(box, line, R.color.ink, 13, false);
                addText(box, Format.advice(s.percent, threshold, s.classesNeeded, s.canMiss, s.riskLevel),
                        R.color.muted, 13, false);
                graph.addView(box);
            }
        }

        // Weekday absence pattern
        JSONObject pat = parseObject(patternsJson);
        JSONArray days = pat == null ? null : pat.optJSONArray("weekdays");
        LinearLayout week = addSection(content, getString(R.string.weekday_heading));
        addText(week, getString(R.string.weekday_note), R.color.muted, 13, false);
        if (days != null && days.length() > 0) {
            String[] labels = new String[days.length()];
            float[][] values = new float[1][days.length()];
            StringBuilder text = new StringBuilder();
            for (int i = 0; i < days.length(); i++) {
                JSONObject d = days.optJSONObject(i);
                labels[i] = Format.shortDay(d.optString("day"));
                values[0][i] = (float) (d.optDouble("absence_rate") * 100);
                if (i > 0) text.append(" · ");
                text.append(labels[i]).append(' ').append(d.optInt("absent")).append('/').append(d.optInt("classes"));
            }
            BarChartView chart = new BarChartView(this);
            chart.setData(labels, values, new int[]{getColor(R.color.margin_red)}, new String[]{"Absent"}, 100f, Float.NaN, "%");
            week.addView(chart);
            addText(week, text.toString(), R.color.muted, 13, false);
        }
        JSONArray findings = pat == null ? null : pat.optJSONArray("findings");
        if (findings == null || findings.length() == 0) {
            addText(week, getString(R.string.no_patterns), R.color.present, 14, false).setPadding(0, p, 0, 0);
        } else {
            for (int i = 0; i < findings.length(); i++) {
                JSONObject fd = findings.optJSONObject(i);
                addText(week, fd.optString("title"), "strong".equals(fd.optString("strength")) ? R.color.margin_red
                        : R.color.amber, 15, true).setPadding(0, p, 0, 0);
                addText(week, fd.optString("detail"), R.color.ink, 13, false);
            }
        }
    }

    private void addSegment(LinearLayout bar, int weight, int colorRes) {
        if (weight <= 0) return;
        View seg = new View(this);
        seg.setBackgroundColor(getColor(colorRes));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                0, LinearLayout.LayoutParams.MATCH_PARENT, weight);
        bar.addView(seg, lp);
    }

    private static JSONObject parseObject(String json) {
        if (json == null || json.isEmpty()) return null;
        try {
            return new JSONObject(json);
        } catch (Exception e) {
            return null;
        }
    }
}
