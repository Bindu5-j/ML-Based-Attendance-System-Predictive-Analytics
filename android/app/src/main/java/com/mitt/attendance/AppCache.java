package com.mitt.attendance;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONException;
import org.json.JSONObject;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

/**
 * Lightweight stale-while-revalidate cache for student attendance JSON responses.
 * Keys are scoped by the active student USN and wiped on logout or session expiry.
 */
public final class AppCache {

    private static final String FILE = "attendance_cache";
    private static final String TS_SUFFIX = "_ts";
    public static final long SUMMARY_TTL_MS = 30_000L;
    public static final long HISTORY_TTL_MS = 60_000L;
    public static final long NOTICES_TTL_MS = 20_000L;

    public static final String KEY_SUMMARY = "summary";
    public static final String KEY_NOTIFICATIONS = "notifications";

    private static final Map<String, CacheEntry> MEMORY = new ConcurrentHashMap<>();

    private static final class CacheEntry {
        final JSONObject data;
        final long savedAt;

        CacheEntry(JSONObject data, long savedAt) {
            this.data = data;
            this.savedAt = savedAt;
        }
    }

    private AppCache() {
    }

    public static String historyKey(String month) {
        return "history_" + (month == null || month.isEmpty() ? "latest" : month);
    }

    private static String scoped(Context context, String key) {
        String usn = new Prefs(context).usn();
        return (usn == null ? "" : usn) + ":" + key;
    }

    public static JSONObject get(Context context, String key) {
        String fullKey = scoped(context, key);
        CacheEntry mem = MEMORY.get(fullKey);
        if (mem != null) return mem.data;
        SharedPreferences sp = context.getApplicationContext().getSharedPreferences(FILE, Context.MODE_PRIVATE);
        String raw = sp.getString(fullKey, null);
        if (raw == null) return null;
        try {
            JSONObject obj = new JSONObject(raw);
            long ts = sp.getLong(fullKey + TS_SUFFIX, 0L);
            MEMORY.put(fullKey, new CacheEntry(obj, ts));
            return obj;
        } catch (JSONException e) {
            return null;
        }
    }

    public static boolean isFresh(Context context, String key, long ttlMs) {
        String fullKey = scoped(context, key);
        CacheEntry mem = MEMORY.get(fullKey);
        long savedAt;
        if (mem != null) {
            savedAt = mem.savedAt;
        } else {
            SharedPreferences sp = context.getApplicationContext().getSharedPreferences(FILE, Context.MODE_PRIVATE);
            savedAt = sp.getLong(fullKey + TS_SUFFIX, 0L);
        }
        return savedAt > 0 && (System.currentTimeMillis() - savedAt) < ttlMs;
    }

    public static void put(Context context, String key, JSONObject value) {
        if (value == null) return;
        String fullKey = scoped(context, key);
        long now = System.currentTimeMillis();
        MEMORY.put(fullKey, new CacheEntry(value, now));
        SharedPreferences sp = context.getApplicationContext().getSharedPreferences(FILE, Context.MODE_PRIVATE);
        sp.edit().putString(fullKey, value.toString()).putLong(fullKey + TS_SUFFIX, now).apply();
    }

    public static void invalidate(Context context, String key) {
        String fullKey = scoped(context, key);
        MEMORY.remove(fullKey);
        SharedPreferences sp = context.getApplicationContext().getSharedPreferences(FILE, Context.MODE_PRIVATE);
        sp.edit().remove(fullKey).remove(fullKey + TS_SUFFIX).apply();
    }

    public static void invalidateAttendance(Context context) {
        invalidate(context, KEY_SUMMARY);
        invalidate(context, KEY_NOTIFICATIONS);
        invalidate(context, historyKey(null));
    }

    public static void clearAll(Context context) {
        MEMORY.clear();
        SharedPreferences sp = context.getApplicationContext().getSharedPreferences(FILE, Context.MODE_PRIVATE);
        sp.edit().clear().apply();
    }
}
