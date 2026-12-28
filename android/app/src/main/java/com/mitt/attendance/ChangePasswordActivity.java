package com.mitt.attendance;

import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ProgressBar;
import android.widget.TextView;

import org.json.JSONException;
import org.json.JSONObject;

/** Change password. On first login the student must do this before seeing anything else. */
public class ChangePasswordActivity extends BaseActivity {

    public static final String EXTRA_FORCED = "forced";

    private EditText current, next, repeat;
    private Button save;
    private ProgressBar progress;
    private TextView error;
    private boolean forced;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_change_password);
        forced = getIntent().getBooleanExtra(EXTRA_FORCED, false);
        current = findViewById(R.id.current_password);
        next = findViewById(R.id.new_password);
        repeat = findViewById(R.id.repeat_password);
        save = findViewById(R.id.save_button);
        progress = findViewById(R.id.progress);
        error = findViewById(R.id.error);
        show(findViewById(R.id.forced_note), forced);
        save.setOnClickListener(v -> submit());
    }

    private void submit() {
        error.setVisibility(View.GONE);
        String cur = current.getText().toString();
        String nw = next.getText().toString();
        if (cur.isEmpty()) {
            current.setError(getString(R.string.error_password_required));
            return;
        }
        if (!isStrong(nw)) {
            next.setError(getString(R.string.error_weak_password));
            return;
        }
        if (!nw.equals(repeat.getText().toString())) {
            repeat.setError(getString(R.string.error_password_mismatch));
            return;
        }
        save.setEnabled(false);
        show(progress, true);
        JSONObject body = new JSONObject();
        try {
            body.put("current_password", cur).put("new_password", nw);
        } catch (JSONException ignored) {
            // plain strings
        }
        api().postJson("/auth/change-password", body, new ApiClient.Callback() {
            @Override
            public void onSuccess(JSONObject result) {
                if (gone()) return;
                toast(getString(R.string.password_changed));
                if (forced) {
                    Intent i = new Intent(ChangePasswordActivity.this, MainActivity.class);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
                    startActivity(i);
                }
                finish();
            }

            @Override
            public void onError(ApiClient.ApiException e) {
                if (gone()) return;
                save.setEnabled(true);
                show(progress, false);
                showError(e, error);
            }
        });
    }

    /** Same rule as the server: 8+ characters with both letters and digits. */
    static boolean isStrong(String pw) {
        if (pw == null || pw.length() < 8) return false;
        boolean letter = false, digit = false;
        for (char c : pw.toCharArray()) {
            if (Character.isLetter(c)) letter = true;
            if (Character.isDigit(c)) digit = true;
        }
        return letter && digit;
    }

    @Override
    @SuppressWarnings("deprecation") // simplest back handling that works on every Android version (API 24+)
    public void onBackPressed() {
        if (forced) {
            logout(); // leaving the forced screen means logging out, not skipping the change
        } else {
            super.onBackPressed();
        }
    }
}
