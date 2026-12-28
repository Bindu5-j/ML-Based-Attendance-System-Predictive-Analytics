package com.mitt.attendance;

import android.content.Intent;
import android.content.res.ColorStateList;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import com.mitt.attendance.data.AttendanceRepository;
import com.mitt.attendance.data.local.AttendanceHistoryEntity;
import com.mitt.attendance.data.local.SubjectAttendanceEntity;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/**
 * Dedicated per-subject detail screen opened when tapping any subject bar or card.
 * Displays faculty, counts (conducted/present/absent/excused), ML/baseline forecast,
 * chronological cumulative Attendance Trend line chart, and offline class-by-class history.
 */
public class SubjectDetailActivity extends BaseActivity {

    public static final String EXTRA_SUBJECT_ID = "subject_id";
    public static final String EXTRA_SUBJECT_CODE = "subject_code";
    public static final String EXTRA_SUBJECT_NAME = "subject_name";

    private int subjectId;
    private String subjectCode, subjectName;

    private TextView codeView, nameView, facultyView, percentView, statusBadge;
    private TextView statConducted, statPresent, statAbsent, statExcused;
    private TextView predictionLine, adviceView, trendSub, historyEmpty;
    private ProgressBar progressBar;
    private TrendLineChartView trendChart;
    private LinearLayout historyList;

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
        setContentView(R.layout.activity_subject_detail);
        applySystemInsets(findViewById(R.id.top_header), null);

        subjectId = getIntent().getIntExtra(EXTRA_SUBJECT_ID, 0);
        subjectCode = getIntent().getStringExtra(EXTRA_SUBJECT_CODE);
        subjectName = getIntent().getStringExtra(EXTRA_SUBJECT_NAME);
        if (subjectCode == null) subjectCode = "";
        if (subjectName == null) subjectName = "";

        codeView = findViewById(R.id.detail_code);
        nameView = findViewById(R.id.detail_name);
        facultyView = findViewById(R.id.detail_faculty);
        percentView = findViewById(R.id.detail_percent);
        statusBadge = findViewById(R.id.detail_status);
        progressBar = findViewById(R.id.detail_progress);
        statConducted = findViewById(R.id.stat_conducted);
        statPresent = findViewById(R.id.stat_present);
        statAbsent = findViewById(R.id.stat_absent);
        statExcused = findViewById(R.id.stat_excused);
        predictionLine = findViewById(R.id.detail_prediction_line);
        adviceView = findViewById(R.id.detail_advice);
        trendSub = findViewById(R.id.detail_trend_sub);
        trendChart = findViewById(R.id.detail_trend_chart);
        historyEmpty = findViewById(R.id.detail_history_empty);
        historyList = findViewById(R.id.detail_history_list);

        codeView.setText(subjectCode);
        nameView.setText(subjectName);
        facultyView.setText(R.string.faculty_unassigned);

        findViewById(R.id.btn_back).setOnClickListener(v -> finish());
        findViewById(R.id.btn_open_records).setOnClickListener(v -> {
            Intent i = new Intent(this, RecordsActivity.class);
            i.putExtra(RecordsActivity.EXTRA_SUBJECT_ID, subjectId);
            i.putExtra(RecordsActivity.EXTRA_SUBJECT_CODE, subjectCode);
            i.putExtra(RecordsActivity.EXTRA_SUBJECT_TITLE, subjectCode + " · " + subjectName);
            startActivity(i);
        });

        loadLocal();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (prefs().token() != null && !prefs().isSessionExpiredLocally()) {
            loadLocal();
        }
    }

    private void loadLocal() {
        repo().loadSubjectDetailLocal(subjectCode, snap -> {
            if (gone()) return;
            render(snap);
        });
    }

    private void render(AttendanceRepository.SubjectDetailSnapshot snap) {
        double threshold = snap.profile != null && snap.profile.threshold > 0
                ? snap.profile.threshold : 75.0;
        String thrStr = String.format(Locale.US, "%.0f", threshold);

        SubjectAttendanceEntity s = snap.subject;
        List<AttendanceHistoryEntity> asc = snap.historyAsc == null
                ? new ArrayList<>() : snap.historyAsc;

        String faculty = s != null ? s.facultyName : null;
        if (faculty == null || faculty.trim().isEmpty()) {
            for (int i = asc.size() - 1; i >= 0; i--) {
                String fn = asc.get(i).facultyName;
                if (fn != null && !fn.trim().isEmpty()) {
                    faculty = fn;
                    break;
                }
            }
        }
        facultyView.setText(faculty != null && !faculty.trim().isEmpty()
                ? getString(R.string.faculty_prefix_fmt, faculty)
                : getString(R.string.faculty_unassigned));

        if (s != null) {
            subjectId = s.subjectId;
            if (s.code != null) codeView.setText(s.code);
            if (s.name != null) nameView.setText(s.name);

            percentView.setText(Format.percent(s.percent));
            boolean low = s.percent != null && s.percent < threshold;
            percentView.setTextColor(getColor(low ? R.color.margin_red
                    : s.percent != null ? R.color.present : R.color.muted));
            styleTableStatus(statusBadge, s.percent, threshold, s.riskLevel);

            progressBar.setProgress(s.percent == null ? 0 : (int) Math.min(100, Math.max(0, Math.round(s.percent))));
            progressBar.setProgressTintList(ColorStateList.valueOf(getColor(
                    low ? R.color.margin_red : "medium".equals(s.riskLevel) ? R.color.amber : R.color.present)));

            statConducted.setText(String.valueOf(s.held));
            statPresent.setText(String.valueOf(s.present));
            statAbsent.setText(String.valueOf(s.absent));
            statExcused.setText(String.valueOf(s.excused));

            StringBuilder predText = new StringBuilder();
            predText.append("Projected end-of-semester: ").append(Format.percent(s.projectedPercent));
            if (s.mlPredictedPercent != null) {
                predText.append(" · ML forecast: ").append(Format.percent(s.mlPredictedPercent));
            }
            if (s.remainingSessions > 0) {
                predText.append(" (").append(s.remainingSessions).append(" remaining planned)");
            }
            predictionLine.setText(predText.toString());
            adviceView.setText(Format.advice(s.percent, threshold, s.classesNeeded, s.canMiss, s.riskLevel));
        }

        // Real chronological trend progression from closed sessions in Room
        trendSub.setText(getString(R.string.subject_trend_sub, thrStr));
        boolean excusedAsPresent = s != null && s.excused > 0 && s.attended > s.present;
        List<String> dates = new ArrayList<>(asc.size());
        List<String> statuses = new ArrayList<>(asc.size());
        for (AttendanceHistoryEntity h : asc) {
            dates.add(h.sessionDate);
            statuses.add(h.status);
        }
        List<Format.TrendPoint> points = Format.buildCumulativeTrend(dates, statuses, excusedAsPresent);
        trendChart.setData(points, threshold, getString(R.string.trend_empty_state));

        // Render class-by-class history newest-first
        historyList.removeAllViews();
        if (asc.isEmpty()) {
            show(historyEmpty, true);
            return;
        }
        show(historyEmpty, false);
        LayoutInflater inflater = LayoutInflater.from(this);
        for (int i = asc.size() - 1; i >= 0; i--) {
            AttendanceHistoryEntity r = asc.get(i);
            View row = inflater.inflate(R.layout.item_record, historyList, false);
            TextView subj = row.findViewById(R.id.record_subject);
            TextView date = row.findViewById(R.id.record_date);
            TextView statusPill = row.findViewById(R.id.record_status);
            TextView note = row.findViewById(R.id.record_note);

            String title = Format.date(r.sessionDate) + ", " + Format.time(r.startTime);
            subj.setText(title);
            StringBuilder sub = new StringBuilder();
            if (r.facultyName != null && !r.facultyName.isEmpty()) {
                sub.append(r.facultyName);
            }
            if (r.sessionTopic != null && !r.sessionTopic.isEmpty()) {
                if (sub.length() > 0) sub.append(" · ");
                sub.append(r.sessionTopic);
            }
            if (sub.length() == 0) {
                sub.append(r.method == null ? "" : r.method);
            }
            date.setText(sub.toString());

            String status = r.status == null ? "absent" : r.status;
            int bg = "present".equals(status) ? R.color.risk_green_bg
                    : "excused".equals(status) ? R.color.risk_yellow_bg : R.color.risk_red_bg;
            int fg = "present".equals(status) ? R.color.risk_green_text
                    : "excused".equals(status) ? R.color.risk_yellow_text : R.color.risk_red_text;
            stylePill(statusPill, Format.statusLabel(status), bg, fg);

            String req = r.absenceRequestStatus;
            if ("pending_sync".equals(req)) {
                note.setText(R.string.pending_sync_label);
                note.setVisibility(View.VISIBLE);
            } else if (req != null && !req.isEmpty()) {
                note.setText(getString(R.string.reason_state, Format.requestStatusLabel(req)));
                note.setVisibility(View.VISIBLE);
            } else if ("absent".equals(status)) {
                note.setText(R.string.tap_to_explain);
                note.setVisibility(View.VISIBLE);
                row.setOnClickListener(v -> {
                    Intent intent = new Intent(this, SubmitReasonActivity.class);
                    intent.putExtra(SubmitReasonActivity.EXTRA_ATTENDANCE_ID, r.attendanceId);
                    intent.putExtra(SubmitReasonActivity.EXTRA_SUBJECT, subjectCode + " · " + subjectName);
                    intent.putExtra(SubmitReasonActivity.EXTRA_DATE,
                            Format.date(r.sessionDate) + ", " + Format.time(r.startTime));
                    startActivity(intent);
                });
            } else {
                note.setVisibility(View.GONE);
            }
            historyList.addView(row);
        }
    }
}
