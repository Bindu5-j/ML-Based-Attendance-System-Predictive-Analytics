package com.mitt.attendance;

import android.content.Intent;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.LayoutInflater;
import android.view.View;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.Spinner;
import android.widget.TextView;

import com.mitt.attendance.data.AttendanceRepository;
import com.mitt.attendance.data.SyncState;
import com.mitt.attendance.data.local.AttendanceHistoryEntity;
import com.mitt.attendance.data.local.MonthlySummaryEntity;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Offline-first Attendance History:
 * Reads monthly aggregates and class-by-class history directly from Room so charts, month chips,
 * status/subject/date filters, and Load More work even when the backend server is offline.
 */
public class HistoryActivity extends BaseActivity {

    private static final int DAYS_PAGE_SIZE = 10;
    private static final String[] STATUS_KEYS = {"", "present", "absent", "excused"};
    private static final String[] STATUS_LABELS = {"All", "Present", "Absent", "Excused"};

    private LinearLayout errorCard, skeletonView, emptyCard, historyContent;
    private LinearLayout monthChips, statusChips, daysContainer;
    private TextView syncBadge, lastSyncedText, errorText, dailyHeading, filteredEmpty;
    private ProgressBar syncSpinner;
    private BarChartView monthlyChart;
    private Spinner subjectFilter;
    private EditText dateFilter;
    private Button loadMoreButton;

    private String selectedMonth = "";
    private String selectedStatus = "";
    private String selectedSubject = "";
    private String selectedDatePrefix = "";
    private int visibleDaysLimit = DAYS_PAGE_SIZE;
    private final List<String> subjectOptions = new ArrayList<>();
    private final List<String> lastRenderedSubjects = new ArrayList<>();
    private boolean hasLocalData = false;
    private List<AttendanceHistoryEntity> currentRecords = new ArrayList<>();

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
        setContentView(R.layout.activity_history);
        setTitle(R.string.history_title);
        attachBottomNav(R.id.nav_history);

        syncBadge = findViewById(R.id.sync_badge);
        syncSpinner = findViewById(R.id.sync_spinner);
        lastSyncedText = findViewById(R.id.last_synced_text);
        errorCard = findViewById(R.id.error_card);
        errorText = findViewById(R.id.error);
        skeletonView = findViewById(R.id.skeleton_view);
        emptyCard = findViewById(R.id.empty_card);
        historyContent = findViewById(R.id.history_content);
        monthlyChart = findViewById(R.id.monthly_chart);
        monthChips = findViewById(R.id.month_chips);
        dailyHeading = findViewById(R.id.daily_heading);
        statusChips = findViewById(R.id.status_chips);
        subjectFilter = findViewById(R.id.subject_filter);
        dateFilter = findViewById(R.id.date_filter);
        daysContainer = findViewById(R.id.days_container);
        filteredEmpty = findViewById(R.id.filtered_empty);
        loadMoreButton = findViewById(R.id.load_more_days);

        findViewById(R.id.retry_button).setOnClickListener(v -> triggerSync(selectedMonth));
        findViewById(R.id.open_records_button).setOnClickListener(v -> startActivity(new Intent(this, RecordsActivity.class)));
        loadMoreButton.setOnClickListener(v -> {
            visibleDaysLimit += DAYS_PAGE_SIZE;
            renderDays();
        });

        dateFilter.addTextChangedListener(new TextWatcher() {
            @Override
            public void beforeTextChanged(CharSequence s, int start, int count, int after) {}

            @Override
            public void onTextChanged(CharSequence s, int start, int before, int count) {}

            @Override
            public void afterTextChanged(Editable s) {
                String next = s == null ? "" : s.toString().trim();
                if (!next.equals(selectedDatePrefix)) {
                    selectedDatePrefix = next;
                    visibleDaysLimit = DAYS_PAGE_SIZE;
                    reloadLocalOnly();
                }
            }
        });

        applySyncState(syncBadge, lastSyncedText, syncSpinner, SyncState.OFFLINE, prefs().lastSyncAt());
        show(historyContent, false);
        setSkeletonVisible(skeletonView, true);
        buildStatusChips();
        reloadLocalThenSync(true);
    }

    private void buildStatusChips() {
        statusChips.removeAllViews();
        int padH = (int) (14 * getResources().getDisplayMetrics().density);
        int padV = (int) (7 * getResources().getDisplayMetrics().density);
        int gap = (int) (8 * getResources().getDisplayMetrics().density);
        for (int i = 0; i < STATUS_KEYS.length; i++) {
            final String key = STATUS_KEYS[i];
            TextView chip = new TextView(this);
            chip.setText(STATUS_LABELS[i]);
            chip.setTextSize(13);
            chip.setPadding(padH, padV, padH, padV);
            boolean active = key.equals(selectedStatus);
            chip.setBackgroundResource(active ? R.drawable.chip_selected_bg : R.drawable.chip_bg);
            chip.setTextColor(getColor(active ? R.color.surface : R.color.ink));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
            lp.setMarginEnd(gap);
            chip.setLayoutParams(lp);
            chip.setOnClickListener(v -> {
                selectedStatus = key;
                visibleDaysLimit = DAYS_PAGE_SIZE;
                buildStatusChips();
                reloadLocalOnly();
            });
            statusChips.addView(chip);
        }
    }

    private void reloadLocalOnly() {
        reloadLocalThenSync(false);
    }

    private void reloadLocalThenSync(boolean syncRemote) {
        repo().loadHistoryLocal(selectedMonth, selectedStatus, selectedSubject, selectedDatePrefix, snap -> {
            if (gone()) return;
            renderSnapshot(snap);
            if (syncRemote) {
                triggerSync(selectedMonth);
            }
        });
    }

    private void triggerSync(String month) {
        String monthParam = (month == null || month.isEmpty()) ? null : month;
        repo().syncNow(monthParam, (state, lastSyncedAt, authExpired) -> {
            if (gone()) return;
            if (authExpired) {
                handleSessionExpired();
                return;
            }
            applySyncState(syncBadge, lastSyncedText, syncSpinner, state, lastSyncedAt);
            if (state == SyncState.ONLINE) {
                show(errorCard, false);
                reloadLocalOnly();
            } else if (state == SyncState.OFFLINE && !hasLocalData) {
                setSkeletonVisible(skeletonView, false);
                show(historyContent, false);
                show(emptyCard, false);
                errorText.setText(getString(R.string.initial_sync_body));
                show(errorCard, true);
            }
        });
    }

    private void renderSnapshot(AttendanceRepository.HistorySnapshot snap) {
        setSkeletonVisible(skeletonView, false);
        List<MonthlySummaryEntity> months = snap.months;
        boolean anyData = (months != null && !months.isEmpty())
                || (snap.records != null && !snap.records.isEmpty());
        hasLocalData = anyData;

        if (!anyData) {
            show(historyContent, false);
            show(emptyCard, true);
            return;
        }
        show(emptyCard, false);
        show(errorCard, false);
        show(historyContent, true);

        if (snap.chosenMonth != null && !snap.chosenMonth.isEmpty()) {
            selectedMonth = snap.chosenMonth;
        }
        currentRecords = snap.records == null ? new ArrayList<>() : snap.records;

        // Monthly bar chart
        if (months != null && !months.isEmpty()) {
            int n = months.size();
            String[] labels = new String[n];
            float[][] values = new float[1][n];
            for (int i = 0; i < n; i++) {
                MonthlySummaryEntity m = months.get(i);
                labels[i] = Format.monthShort(m.month);
                values[0][i] = m.percent == null ? Float.NaN : m.percent.floatValue();
            }
            monthlyChart.setData(labels, values, new int[]{getColor(R.color.series_blue)},
                    new String[]{getString(R.string.series_now)}, 100f, Float.NaN, "%");

            monthChips.removeAllViews();
            int padH = (int) (14 * getResources().getDisplayMetrics().density);
            int padV = (int) (8 * getResources().getDisplayMetrics().density);
            int gap = (int) (8 * getResources().getDisplayMetrics().density);
            for (int i = n - 1; i >= 0; i--) {
                MonthlySummaryEntity m = months.get(i);
                final String ym = m.month;
                boolean active = ym.equals(selectedMonth);
                String pctText = Format.percent(m.percent);
                TextView chip = new TextView(this);
                chip.setText(Format.monthLabel(ym) + " · " + pctText);
                chip.setTextSize(13);
                chip.setPadding(padH, padV, padH, padV);
                chip.setBackgroundResource(active ? R.drawable.chip_selected_bg : R.drawable.chip_bg);
                chip.setTextColor(getColor(active ? R.color.surface : R.color.ink));
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                        LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
                lp.setMarginEnd(gap);
                chip.setLayoutParams(lp);
                chip.setOnClickListener(v -> {
                    if (!ym.equals(selectedMonth)) {
                        selectedMonth = ym;
                        visibleDaysLimit = DAYS_PAGE_SIZE;
                        reloadLocalThenSync(true);
                    }
                });
                monthChips.addView(chip);
            }
        }

        if (!selectedDatePrefix.isEmpty()) {
            dailyHeading.setText(selectedDatePrefix);
        } else if (!selectedMonth.isEmpty()) {
            dailyHeading.setText(getString(R.string.daily_heading, Format.monthLabel(selectedMonth)));
        } else {
            dailyHeading.setText(R.string.history_title);
        }

        // Keep subject Spinner stable across local reloads unless subject list changed
        List<String> incoming = snap.allSubjects == null ? new ArrayList<>() : snap.allSubjects;
        if (!incoming.equals(lastRenderedSubjects)) {
            lastRenderedSubjects.clear();
            lastRenderedSubjects.addAll(incoming);
            subjectOptions.clear();
            subjectOptions.add("");
            subjectOptions.addAll(incoming);
            List<String> display = new ArrayList<>();
            display.add(getString(R.string.all_subjects));
            display.addAll(incoming);
            ArrayAdapter<String> spAdapter = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, display);
            spAdapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
            subjectFilter.setOnItemSelectedListener(null);
            subjectFilter.setAdapter(spAdapter);
            int idx = subjectOptions.indexOf(selectedSubject);
            if (idx >= 0) subjectFilter.setSelection(idx);
            subjectFilter.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
                @Override
                public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                    String next = position >= 0 && position < subjectOptions.size() ? subjectOptions.get(position) : "";
                    if (!next.equals(selectedSubject)) {
                        selectedSubject = next;
                        visibleDaysLimit = DAYS_PAGE_SIZE;
                        reloadLocalOnly();
                    }
                }

                @Override
                public void onNothingSelected(AdapterView<?> parent) {
                }
            });
        }

        renderDays();
    }

    private void renderDays() {
        daysContainer.removeAllViews();
        if (currentRecords == null || currentRecords.isEmpty()) {
            show(filteredEmpty, true);
            show(loadMoreButton, false);
            return;
        }
        show(filteredEmpty, false);

        Map<String, List<AttendanceHistoryEntity>> grouped = new LinkedHashMap<>();
        for (AttendanceHistoryEntity rec : currentRecords) {
            String d = rec.sessionDate == null ? "" : rec.sessionDate;
            List<AttendanceHistoryEntity> list = grouped.get(d);
            if (list == null) {
                list = new ArrayList<>();
                grouped.put(d, list);
            }
            list.add(rec);
        }

        List<Map.Entry<String, List<AttendanceHistoryEntity>>> dayEntries = new ArrayList<>(grouped.entrySet());
        LayoutInflater inflater = LayoutInflater.from(this);
        int limit = Math.min(visibleDaysLimit, dayEntries.size());
        int dp = (int) getResources().getDisplayMetrics().density;

        for (int i = 0; i < limit; i++) {
            Map.Entry<String, List<AttendanceHistoryEntity>> entry = dayEntries.get(i);
            String date = entry.getKey();
            List<AttendanceHistoryEntity> classes = entry.getValue();

            int pCount = 0, aCount = 0;
            String weekday = "";
            for (AttendanceHistoryEntity c : classes) {
                if ("present".equals(c.status)) pCount++;
                else if ("absent".equals(c.status)) aCount++;
                if (weekday.isEmpty() && c.weekday != null && !c.weekday.isEmpty()) {
                    weekday = c.weekday;
                }
            }

            View card = inflater.inflate(R.layout.item_history_day, daysContainer, false);
            String headerText = weekday.isEmpty()
                    ? Format.date(date)
                    : Format.shortDay(weekday) + ", " + Format.date(date);
            ((TextView) card.findViewById(R.id.day_header)).setText(headerText);
            ((TextView) card.findViewById(R.id.day_summary)).setText(pCount + "P · " + aCount + "A");

            LinearLayout list = card.findViewById(R.id.day_classes);
            for (AttendanceHistoryEntity c : classes) {
                LinearLayout row = new LinearLayout(this);
                row.setOrientation(LinearLayout.HORIZONTAL);
                row.setPadding(0, 4 * dp, 0, 4 * dp);

                TextView info = new TextView(this);
                String timeText = Format.time(c.startTime);
                StringBuilder details = new StringBuilder();
                if (!timeText.isEmpty()) details.append(timeText).append(" · ");
                details.append(safeText(c.subjectCode)).append(' ').append(safeText(c.subjectName));
                if (c.facultyName != null && !c.facultyName.isEmpty()) {
                    details.append("\n").append(getString(R.string.faculty_prefix, c.facultyName));
                }
                if (c.sessionTopic != null && !c.sessionTopic.isEmpty()) {
                    details.append(" · ").append(c.sessionTopic);
                } else if (c.method != null && !c.method.isEmpty()) {
                    details.append(" · ").append(c.method.toUpperCase(java.util.Locale.ROOT));
                }
                info.setText(details.toString());
                info.setTextColor(getColor(R.color.ink));
                info.setTextSize(13);
                info.setLayoutParams(new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
                row.addView(info);

                TextView st = new TextView(this);
                String status = c.status == null ? "absent" : c.status;
                st.setText(Format.statusLabel(status));
                st.setTextSize(12);
                st.setTypeface(st.getTypeface(), android.graphics.Typeface.BOLD);
                st.setBackgroundResource(R.drawable.badge);
                st.setPadding(8 * dp, 2 * dp, 8 * dp, 2 * dp);
                int bg = "present".equals(status) ? R.color.risk_green_bg
                        : "excused".equals(status) ? R.color.risk_yellow_bg : R.color.risk_red_bg;
                int fg = "present".equals(status) ? R.color.risk_green_text
                        : "excused".equals(status) ? R.color.risk_yellow_text : R.color.risk_red_text;
                st.setTextColor(getColor(fg));
                android.graphics.drawable.Drawable bgD = st.getBackground();
                if (bgD instanceof android.graphics.drawable.GradientDrawable) {
                    ((android.graphics.drawable.GradientDrawable) bgD.mutate()).setColor(getColor(bg));
                }
                row.addView(st);
                list.addView(row);
            }
            daysContainer.addView(card);
        }
        show(loadMoreButton, limit < dayEntries.size());
    }

    private static String safeText(String s) {
        return s == null ? "" : s;
    }
}
