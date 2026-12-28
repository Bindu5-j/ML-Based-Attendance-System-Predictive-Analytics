package com.mitt.attendance;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/**
 * Phone notifications without Firebase: the app asks the college server for news about every 15 minutes
 * (Android's JobScheduler decides the exact time and only runs it with a network connection) and shows
 * anything new - attendance marks, shortage warnings, leave decisions, announcements.
 * For instant push you would add Firebase Cloud Messaging, which needs a Firebase project.
 */
public final class Notices {

    static final int JOB_ID = 4201;
    static final String CHANNEL_UPDATES = "updates";
    static final String CHANNEL_IMPORTANT = "important";
    private static final int MAX_SINGLE = 4;  // more than this at once -> one summary notification

    private Notices() {
    }

    /** Start (or keep) the periodic background check. Safe to call often. */
    public static void schedule(Context context) {
        JobScheduler js = context.getSystemService(JobScheduler.class);
        if (js == null) return;
        for (JobInfo j : js.getAllPendingJobs()) if (j.getId() == JOB_ID) return;
        JobInfo job = new JobInfo.Builder(JOB_ID, new ComponentName(context, NoticeJobService.class))
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setPeriodic(15 * 60 * 1000L)
                .setPersisted(true)  // survives a phone restart
                .build();
        js.schedule(job);
    }

    public static void cancel(Context context) {
        JobScheduler js = context.getSystemService(JobScheduler.class);
        if (js != null) js.cancel(JOB_ID);
        NotificationManager nm = context.getSystemService(NotificationManager.class);
        if (nm != null) nm.cancelAll();
    }

    static void createChannels(Context context) {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationManager nm = context.getSystemService(NotificationManager.class);
        if (nm == null) return;
        nm.createNotificationChannel(new NotificationChannel(CHANNEL_UPDATES,
                context.getString(R.string.channel_updates), NotificationManager.IMPORTANCE_DEFAULT));
        nm.createNotificationChannel(new NotificationChannel(CHANNEL_IMPORTANT,
                context.getString(R.string.channel_important), NotificationManager.IMPORTANCE_HIGH));
    }

    static boolean allowed(Context context) {
        if (Build.VERSION.SDK_INT >= 33
                && context.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                != PackageManager.PERMISSION_GRANTED) {
            return false;
        }
        NotificationManager nm = context.getSystemService(NotificationManager.class);
        return nm != null && nm.areNotificationsEnabled();
    }

    /**
     * Handles one reply of GET /me/notifications?since=... : shows items not shown before and remembers them.
     * The very first check only records the time, so a new install does not show weeks of old news.
     */
    static void handle(Context context, JSONObject result) {
        Prefs prefs = new Prefs(context);
        boolean first = prefs.noticeSince() == null;
        String serverTime = result.optString("server_time", null);
        JSONArray arr = result.optJSONArray("items");
        List<JSONObject> fresh = new ArrayList<>();
        List<String> ids = new ArrayList<>();
        for (int i = 0; arr != null && i < arr.length(); i++) {
            JSONObject o = arr.optJSONObject(i);
            String id = o.optString("id");
            if (!prefs.noticeShown(id)) {
                fresh.add(o);
                ids.add(id);
            }
        }
        if (!first && !fresh.isEmpty() && allowed(context)) show(context, fresh);
        prefs.addNoticesShown(ids);
        if (serverTime != null && !serverTime.isEmpty()) prefs.setNoticeSince(serverTime);
    }

    private static void show(Context context, List<JSONObject> items) {
        createChannels(context);
        NotificationManager nm = context.getSystemService(NotificationManager.class);
        Intent open = new Intent(context, NotificationsActivity.class);
        open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent pi = PendingIntent.getActivity(context, 0, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        if (items.size() > MAX_SINGLE) {
            boolean important = false;
            for (JSONObject o : items) important |= o.optBoolean("important");
            nm.notify(1, build(context, important, context.getString(R.string.notice_many, items.size()),
                    items.get(0).optString("title") + " · " + items.get(1).optString("title") + " …", pi));
            return;
        }
        for (JSONObject o : items) {
            nm.notify(o.optString("id").hashCode(),
                    build(context, o.optBoolean("important"), o.optString("title"), o.optString("body"), pi));
        }
    }

    @SuppressWarnings("deprecation")
    private static Notification build(Context context, boolean important, String title, String body, PendingIntent pi) {
        Notification.Builder b = Build.VERSION.SDK_INT >= 26
                ? new Notification.Builder(context, important ? CHANNEL_IMPORTANT : CHANNEL_UPDATES)
                : new Notification.Builder(context).setPriority(important ? Notification.PRIORITY_HIGH : Notification.PRIORITY_DEFAULT);
        return b.setSmallIcon(R.drawable.ic_notify)
                .setContentTitle(title)
                .setContentText(body)
                .setStyle(new Notification.BigTextStyle().bigText(body))
                .setContentIntent(pi)
                .setAutoCancel(true)
                .build();
    }
}
