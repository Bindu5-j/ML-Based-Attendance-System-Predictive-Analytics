package com.mitt.attendance;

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

/**
 * Explain an absence, optionally attaching a medical certificate or letter (JPG, PNG or PDF, up to 5 MB).
 * Works both online and offline: attachments are safely copied into app-internal storage and queued
 * for WorkManager upload if the server is currently unreachable.
 */
public class SubmitReasonActivity extends BaseActivity {

    public static final String EXTRA_ATTENDANCE_ID = "attendance_id";
    public static final String EXTRA_SUBJECT = "subject";
    public static final String EXTRA_DATE = "date";
    private static final int PICK_FILE = 11;
    private static final int MIN_REASON = 10;

    private EditText reason;
    private TextView fileLabel, error;
    private Button attach, removeFile, submit;
    private ProgressBar progress;
    private Uri fileUri;
    private String fileName;
    private int attendanceId;
    private String subjectText;
    private String dateText;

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
        setContentView(R.layout.activity_submit_reason);
        attendanceId = getIntent().getIntExtra(EXTRA_ATTENDANCE_ID, 0);
        subjectText = getIntent().getStringExtra(EXTRA_SUBJECT);
        dateText = getIntent().getStringExtra(EXTRA_DATE);
        ((TextView) findViewById(R.id.class_subject)).setText(subjectText);
        ((TextView) findViewById(R.id.class_date)).setText(dateText);
        reason = findViewById(R.id.reason);
        fileLabel = findViewById(R.id.file_label);
        attach = findViewById(R.id.attach_button);
        removeFile = findViewById(R.id.remove_file_button);
        submit = findViewById(R.id.submit_button);
        progress = findViewById(R.id.progress);
        error = findViewById(R.id.error);

        attach.setOnClickListener(v -> pickFile());
        removeFile.setOnClickListener(v -> setFile(null, null, 0));
        submit.setOnClickListener(v -> send());
        setFile(null, null, 0);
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
        String name = "attachment";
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
        setFile(uri, name, size);
    }

    private void setFile(Uri uri, String name, long size) {
        fileUri = uri;
        fileName = name;
        if (uri == null) {
            fileLabel.setText(R.string.no_file);
        } else {
            String kb = size > 0 ? " (" + Math.max(1, size / 1024) + " KB)" : "";
            fileLabel.setText(name + kb);
        }
        show(removeFile, uri != null);
    }

    private void send() {
        error.setVisibility(View.GONE);
        String text = reason.getText().toString().trim();
        if (text.length() < MIN_REASON) {
            reason.setError(getString(R.string.error_reason_short, MIN_REASON));
            return;
        }
        submit.setEnabled(false);
        attach.setEnabled(false);
        show(progress, true);

        final Uri selectedUri = fileUri;
        final String selectedName = fileName;
        AppExecutors.disk().execute(() -> {
            File copied = null;
            if (selectedUri != null) {
                try {
                    copied = repo().copyUriToPendingFile(getContentResolver(), selectedUri, selectedName);
                } catch (Exception e) {
                    AppExecutors.main(() -> {
                        if (gone()) return;
                        submit.setEnabled(true);
                        attach.setEnabled(true);
                        show(progress, false);
                        error.setText(e.getMessage() != null ? e.getMessage() : getString(R.string.error_upload_failed));
                        error.setVisibility(View.VISIBLE);
                    });
                    return;
                }
            }
            repo().queueAbsenceRequest(attendanceId, subjectText, dateText, text, copied, selectedName,
                    new AttendanceRepository.QueueCallback() {
                        @Override
                        public void onQueued(boolean syncedImmediately, String message) {
                            if (gone()) return;
                            toast(message);
                            setResult(RESULT_OK);
                            finish();
                        }

                        @Override
                        public void onError(String message) {
                            if (gone()) return;
                            submit.setEnabled(true);
                            attach.setEnabled(true);
                            show(progress, false);
                            error.setText(message);
                            error.setVisibility(View.VISIBLE);
                        }
                    });
        });
    }
}
