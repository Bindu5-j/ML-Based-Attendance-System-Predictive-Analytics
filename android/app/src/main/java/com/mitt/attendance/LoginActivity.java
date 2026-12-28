package com.mitt.attendance;

import android.content.Intent;
import android.os.Bundle;
import android.text.method.HideReturnsTransformationMethod;
import android.text.method.PasswordTransformationMethod;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.ImageButton;
import android.widget.ProgressBar;
import android.widget.TextView;

import org.json.JSONException;
import org.json.JSONObject;

/**
 * Screen 2: Clean student login with USN, password, show/hide toggle, and remember-me option.
 * Backend address is configured internally; no technical network fields are exposed.
 */
public class LoginActivity extends BaseActivity {

    private EditText usn, password;
    private CheckBox rememberLogin;
    private ImageButton togglePassword;
    private Button loginButton;
    private ProgressBar progress;
    private TextView error;
    private boolean passwordVisible = false;
    private boolean loggingIn = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        boolean hadToken = prefs().token() != null;
        if (prefs().loggedIn()) {
            startActivity(new Intent(this, MainActivity.class));
            finish();
            return;
        }
        setContentView(R.layout.activity_login);
        usn = findViewById(R.id.usn);
        password = findViewById(R.id.password);
        rememberLogin = findViewById(R.id.remember_login);
        togglePassword = findViewById(R.id.toggle_password);
        loginButton = findViewById(R.id.login_button);
        progress = findViewById(R.id.progress);
        error = findViewById(R.id.error);

        if (hadToken && prefs().isSessionExpiredLocally()) {
            String previousUsn = prefs().usn();
            prefs().clearLogin();
            if (previousUsn != null && !previousUsn.isEmpty()) usn.setText(previousUsn);
            error.setText(R.string.session_expired_reauth);
            error.setVisibility(View.VISIBLE);
        }

        rememberLogin.setChecked(prefs().rememberLogin());
        String lastUsn = prefs().usn();
        if (lastUsn != null && !lastUsn.isEmpty()) {
            usn.setText(lastUsn);
        }

        togglePassword.setOnClickListener(v -> togglePasswordVisibility());
        loginButton.setOnClickListener(v -> attemptLogin());
        password.setOnEditorActionListener((v, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_DONE) {
                attemptLogin();
                return true;
            }
            return false;
        });
    }

    private void togglePasswordVisibility() {
        int selStart = password.getSelectionStart();
        int selEnd = password.getSelectionEnd();
        passwordVisible = !passwordVisible;
        password.setTransformationMethod(passwordVisible
                ? HideReturnsTransformationMethod.getInstance()
                : PasswordTransformationMethod.getInstance());
        togglePassword.setImageResource(passwordVisible ? R.drawable.ic_eye_off : R.drawable.ic_eye);
        togglePassword.setContentDescription(getString(passwordVisible ? R.string.hide_password : R.string.show_password));
        if (selStart >= 0 && selEnd >= 0) {
            password.setSelection(selStart, selEnd);
        }
    }

    private void attemptLogin() {
        if (loggingIn) return;
        error.setVisibility(View.GONE);
        String id = usn.getText().toString().trim().toUpperCase(java.util.Locale.ROOT);
        String pw = password.getText().toString();
        if (id.isEmpty()) {
            usn.setError(getString(R.string.error_usn_required));
            usn.requestFocus();
            return;
        }
        if (pw.isEmpty()) {
            password.setError(getString(R.string.error_password_required));
            password.requestFocus();
            return;
        }
        setBusy(true);
        JSONObject body = new JSONObject();
        try {
            body.put("username", id).put("password", pw);
        } catch (JSONException ignored) {
        }
        new ApiClient(prefs().serverUrl(), null).postJson("/auth/login", body, new ApiClient.Callback() {
            @Override
            public void onSuccess(JSONObject result) {
                if (gone()) return;
                setBusy(false);
                JSONObject user = result.optJSONObject("user");
                if (user == null || !"student".equals(user.optString("role"))) {
                    error.setText(R.string.error_not_student);
                    error.setVisibility(View.VISIBLE);
                    return;
                }
                AppCache.clearAll(LoginActivity.this);
                boolean remember = rememberLogin == null || rememberLogin.isChecked();
                if (!prefs().saveLogin(result.optString("access_token"), user.optString("full_name"), user.optString("username"), remember)) {
                    error.setText(R.string.error_sign_in_failed);
                    error.setVisibility(View.VISIBLE);
                    return;
                }
                com.mitt.attendance.data.AttendanceSyncWorker.schedulePeriodic(LoginActivity.this);
                Intent next = new Intent(LoginActivity.this, user.optBoolean("must_change_password")
                        ? ChangePasswordActivity.class : MainActivity.class);
                next.putExtra(ChangePasswordActivity.EXTRA_FORCED, user.optBoolean("must_change_password"));
                startActivity(next);
                finish();
            }

            @Override
            public void onError(ApiClient.ApiException e) {
                if (gone()) return;
                setBusy(false);
                showError(e, error);
            }
        });
    }

    private void setBusy(boolean busy) {
        loggingIn = busy;
        loginButton.setEnabled(!busy);
        loginButton.setText(busy ? R.string.signing_in : R.string.log_in);
        usn.setEnabled(!busy);
        password.setEnabled(!busy);
        rememberLogin.setEnabled(!busy);
        show(progress, busy);
    }
}
