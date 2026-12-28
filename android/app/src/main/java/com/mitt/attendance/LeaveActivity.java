package com.mitt.attendance;

import android.app.DatePickerDialog;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.Bundle;
import android.provider.OpenableColumns;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ProgressBar;
import android.widget.TextView;

import com.mitt.attendance.data.AppExecutors;
import com.mitt.attendance.data.AttendanceRepository;

import java.io.File;
import java.util.Calendar;

/**
 * Upload a leave certificate for one or more days.
 * Works both online and offline: certificates are safely copied into internal storage and queued
 * in Room as "Waiting to sync" for WorkManager upload when connectivity returns.
 */
public class LeaveActivity extends BaseActivity {

    private static final int PICK_FILE = 21;
    private static final int MIN_REASON = 10;

    private Button startButton, endButton, attach, submit;
    private TextView daysLabel, fileLabel, error;
    private EditText reason;
    private ProgressBar progress;
    // dates as {year, month 1-12, day}; null until chosen
    private int[] start, end;
    private Uri fileUri;
    private String fileName;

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
        setContentView(R.layout.activity_leave);
        startButton = findViewById(R.id.start_button);
        endButton = findViewById(R.id.end_button);
        daysLabel = findViewById(R.id.days_label);
        reason = findViewById(R.id.reason);
        fileLabel = findViewById(R.id.file_label);
        attach = findViewById(R.id.attach_button);
        submit = findViewById(R.id.submit_button);
        progress = findViewById(R.id.progress);
        error = findViewById(R.id.error);

        startButton.setOnClickListener(v -> pickDate(true));
        endButton.setOnClickListener(v -> pickDate(false));
        attach.setOnClickListener(v -> pickFile());
        submit.setOnClickListener(v -> send());
        fileLabel.setText(R.string.no_file);
        updateDates();
    }

    private void pickDate(boolean isStart) {
        int[] current = isStart ? start : (end != null ? end : start);
        Calendar now = Calendar.getInstance();
        int y = current != null ? current[0] : now.get(Calendar.YEAR);
        int m = current != null ? current[1] - 1 : now.get(Calendar.MONTH);
        int d = current != null ? current[2] : now.get(Calendar.DAY_OF_MONTH);
        DatePickerDialog dialog = new DatePickerDialog(this, (view, year, month, day) -> {
            int[] picked = {year, month + 1, day};
            if (isStart) {
                start = picked;
                if (end == null || days() == 0) end = picked; // one-day leave by default
            } else {
                end = picked;
            }
            updateDates();
        }, y, m, d);
        Calendar max = Calendar.getInstance();
        max.add(Calendar.DAY_OF_MONTH, 30); // the server allows leave up to 30 days ahead
        dialog.getDatePicker().setMaxDate(max.getTimeInMillis());
        dialog.show();
    }

    private int days() {
        if (start == null || end == null) return 0;
        return Format.daysInclusive(start[0], start[1], start[2], end[0], end[1], end[2]);
    }

    private void updateDates() {
        startButton.setText(start == null ? getString(R.string.pick_date)
                : Format.date(Format.isoDate(start[0], start[1], start[2])));
        endButton.setText(end == null ? getString(R.string.pick_date)
                : Format.date(Format.isoDate(end[0], end[1], end[2])));
        int n = days();
        if (start != null && end != null && n == 0) {
            daysLabel.setText(R.string.error_dates_order);
        } else if (n > 0) {
            daysLabel.setText(getResources().getQuantityString(R.plurals.leave_days, n, n));
        } else {
            daysLabel.setText("");
        }
    }

    private void pickFile() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        i.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"image/jpeg", "image/png", "application/pdf"});
        startActivityForResult(i, PICK_FILE);
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != PICK_FILE || resultCode != RESULT_OK || data == null || data.getData() == null) return;
        Uri uri = data.getData();
        String name = "certificate";
        long size = -1;
        try (Cursor c = getContentResolver().query(uri, null, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                int n = c.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                int s = c.getColumnIndex(OpenableColumns.SIZE);
                if (n >= 0) name = c.getString(n);
                if (s >= 0 && !c.isNull(s)) size = c.getLong(s);
            }
        }
        if (size > ApiClient.MAX_UPLOAD_BYTES) {
            toast(getString(R.string.error_file_too_large));
            return;
        }
        fileUri = uri;
        fileName = name;
        fileLabel.setText(size > 0 ? name + " (" + Math.max(1, size / 1024) + " KB)" : name);
    }

    private void send() {
        error.setVisibility(View.GONE);
        if (start == null || end == null) {
            showMessage(getString(R.string.error_dates_required));
            return;
        }
        int totalDays = days();
        if (totalDays == 0) {
            showMessage(getString(R.string.error_dates_order));
            return;
        }
        String text = reason.getText().toString().trim();
        if (text.length() < MIN_REASON) {
            reason.setError(getString(R.string.error_reason_short, MIN_REASON));
            return;
        }
        if (fileUri == null) {
            showMessage(getString(R.string.error_certificate_required));
            return;
        }
        setBusy(true);

        final String startIso = Format.isoDate(start[0], start[1], start[2]);
        final String endIso = Format.isoDate(end[0], end[1], end[2]);
        final Uri selectedUri = fileUri;
        final String selectedName = fileName;

        AppExecutors.disk().execute(() -> {
            final File copied;
            try {
                copied = repo().copyUriToPendingFile(getContentResolver(), selectedUri, selectedName);
            } catch (Exception e) {
                AppExecutors.main(() -> {
                    if (gone()) return;
                    setBusy(false);
                    showMessage(e.getMessage() != null ? e.getMessage() : getString(R.string.error_certificate_required));
                });
                return;
            }
            repo().queueLeaveRequest(startIso, endIso, totalDays, text, copied, selectedName,
                    new AttendanceRepository.QueueCallback() {
                        @Override
                        public void onQueued(boolean syncedImmediately, String message) {
                            if (gone()) return;
                            toast(message);
                            startActivity(new Intent(LeaveActivity.this, LeavesActivity.class));
                            finish();
                        }

                        @Override
                        public void onError(String message) {
                            if (gone()) return;
                            setBusy(false);
                            showMessage(message);
                        }
                    });
        });
    }

    private void showMessage(String message) {
        error.setText(message);
        error.setVisibility(View.VISIBLE);
    }

    private void setBusy(boolean busy) {
        submit.setEnabled(!busy);
        attach.setEnabled(!busy);
        startButton.setEnabled(!busy);
        endButton.setEnabled(!busy);
        show(progress, busy);
    }
}
