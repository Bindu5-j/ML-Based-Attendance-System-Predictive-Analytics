package com.mitt.attendance;

import android.content.Context;
import android.content.SharedPreferences;

/**
 * Remembers session preferences and encrypted token on this phone.
 * Backend configuration stays internal; students never configure server addresses.
 */
public final class Prefs {
    private static final String FILE = "attendance_prefs";
    private static final String KEY_TOKEN = "token";
    private static final String KEY_TOKEN_EXP = "token_exp_sec";
    private static final String KEY_NAME = "full_name";
    private static final String KEY_USN = "usn";
    private static final String KEY_LAST_SYNC = "last_sync_at";
    private static final String KEY_UNREAD_COUNT = "unread_count";
    private static final String KEY_REMEMBER_LOGIN = "remember_login";
    private static final String KEY_THEME_MODE = "theme_mode";

    private static volatile boolean sProcessSessionActive = false;

    private final SharedPreferences sp;
    private final Context appContext;

    public Prefs(Context context) {
        this.appContext = context.getApplicationContext();
        this.sp = appContext.getSharedPreferences(FILE, Context.MODE_PRIVATE);
    }

    public String serverUrl() {
        if (isEmulator()) {
            return "http://10.0.2.2:8000";
        }
        return Format.normalizeServerUrl(BuildConfig.DEFAULT_SERVER_URL);
    }

    private static boolean isEmulator() {
        String fp = android.os.Build.FINGERPRINT;
        String hw = android.os.Build.HARDWARE;
        String model = android.os.Build.MODEL;
        return (fp != null && (fp.startsWith("generic") || fp.startsWith("unknown") || fp.contains("emulator")))
                || (hw != null && (hw.contains("goldfish") || hw.contains("ranchu")))
                || (model != null && (model.contains("Emulator") || model.contains("Android SDK built for")));
    }

    public String token() {
        String stored = sp.getString(KEY_TOKEN, null);
        if (stored == null || stored.isEmpty()) return null;
        if (TokenCipher.isEncrypted(stored)) {
            String plain = TokenCipher.decrypt(stored);
            if (plain == null) {
                sp.edit().remove(KEY_TOKEN).apply();
            }
            return plain;
        }
        // One-time seamless migration of legacy plaintext token into Keystore encryption.
        String encrypted = TokenCipher.encrypt(stored);
        if (encrypted != null) {
            sp.edit().putString(KEY_TOKEN, encrypted).apply();
        }
        return stored;
    }

    public boolean isSessionExpiredLocally() {
        long expSec = sp.getLong(KEY_TOKEN_EXP, 0L);
        return expSec > 0L && (System.currentTimeMillis() / 1000L) >= expSec;
    }

    public boolean loggedIn() {
        String tok = token();
        if (tok == null) return false;
        if (isSessionExpiredLocally()) {
            return false;
        }
        return true;
    }

    public String fullName() {
        return sp.getString(KEY_NAME, "");
    }

    public String usn() {
        return sp.getString(KEY_USN, "");
    }

    public long lastSyncAt() {
        return sp.getLong(KEY_LAST_SYNC, 0L);
    }

    public void setLastSyncAt(long epochMs) {
        sp.edit().putLong(KEY_LAST_SYNC, epochMs).apply();
    }

    public int unreadCount() {
        return sp.getInt(KEY_UNREAD_COUNT, 0);
    }

    public void setUnreadCount(int count) {
        sp.edit().putInt(KEY_UNREAD_COUNT, Math.max(0, count)).apply();
    }

    public boolean rememberLogin() {
        return sp.getBoolean(KEY_REMEMBER_LOGIN, true);
    }

    public void setRememberLogin(boolean remember) {
        sp.edit().putBoolean(KEY_REMEMBER_LOGIN, remember).apply();
    }

    public void enforceRememberPolicyOnColdStart() {
        if (!sProcessSessionActive && !rememberLogin()) {
            clearLogin();
        }
        sProcessSessionActive = true;
    }

    public String themeMode() {
        return sp.getString(KEY_THEME_MODE, "system");
    }

    public void setThemeMode(String mode) {
        String safe = ("light".equals(mode) || "dark".equals(mode)) ? mode : "system";
        sp.edit().putString(KEY_THEME_MODE, safe).apply();
    }

    public boolean saveLogin(String token, String fullName, String usn, boolean remember) {
        String encrypted = TokenCipher.encrypt(token);
        if (encrypted == null) {
            return false; // Never store an unencrypted JWT fallback
        }
        sProcessSessionActive = true;
        long expSec = Format.extractJwtExpSeconds(token);
        sp.edit()
                .putString(KEY_TOKEN, encrypted)
                .putLong(KEY_TOKEN_EXP, expSec)
                .putString(KEY_NAME, fullName)
                .putString(KEY_USN, usn)
                .putBoolean(KEY_REMEMBER_LOGIN, remember)
                .apply();
        return true;
    }

    public void saveLogin(String token, String fullName, String usn) {
        saveLogin(token, fullName, usn, rememberLogin());
    }

    public void clearLogin() {
        sp.edit()
                .remove(KEY_TOKEN)
                .remove(KEY_TOKEN_EXP)
                .remove(KEY_NAME)
                .remove(KEY_USN)
                .remove(KEY_LAST_SYNC)
                .remove(KEY_UNREAD_COUNT)
                .remove(KEY_NOTICE_SINCE)
                .remove(KEY_NOTICE_SHOWN)
                .apply();
        AppCache.clearAll(appContext);
    }

    // ---------------------------------------------------------------- notifications already shown on the phone
    private static final String KEY_NOTICE_SINCE = "notice_since";
    private static final String KEY_NOTICE_SHOWN = "notice_shown";
    private static final int MAX_SHOWN = 300;

    /** Server time of the last background check (null before the first one). */
    public String noticeSince() {
        return sp.getString(KEY_NOTICE_SINCE, null);
    }

    public void setNoticeSince(String serverTime) {
        sp.edit().putString(KEY_NOTICE_SINCE, serverTime).apply();
    }

    public boolean noticeShown(String id) {
        return sp.getStringSet(KEY_NOTICE_SHOWN, java.util.Collections.emptySet()).contains(id);
    }

    public void addNoticesShown(java.util.Collection<String> ids) {
        java.util.List<String> all = new java.util.ArrayList<>(
                sp.getStringSet(KEY_NOTICE_SHOWN, java.util.Collections.emptySet()));
        all.addAll(ids);
        if (all.size() > MAX_SHOWN) all = all.subList(all.size() - MAX_SHOWN, all.size());
        sp.edit().putStringSet(KEY_NOTICE_SHOWN, new java.util.HashSet<>(all)).apply();
    }
}
