package com.mitt.attendance.data;

import android.content.Context;
import android.content.Intent;

import androidx.annotation.NonNull;
import androidx.work.BackoffPolicy;
import androidx.work.Constraints;
import androidx.work.ExistingPeriodicWorkPolicy;
import androidx.work.ExistingWorkPolicy;
import androidx.work.NetworkType;
import androidx.work.OneTimeWorkRequest;
import androidx.work.PeriodicWorkRequest;
import androidx.work.WorkManager;
import androidx.work.Worker;
import androidx.work.WorkerParameters;

import com.mitt.attendance.ApiClient;
import com.mitt.attendance.Notices;
import com.mitt.attendance.Prefs;

import java.util.concurrent.TimeUnit;

/**
 * WorkManager background worker that synchronizes queued offline submissions (absence reasons,
 * leave certificates) and pulls fresh attendance, history, predictions, and notifications when
 * network & backend connectivity become available.
 */
public class AttendanceSyncWorker extends Worker {

    public static final String ACTION_SYNC_COMPLETED = "com.mitt.attendance.SYNC_COMPLETED";
    public static final String EXTRA_SYNC_SUCCESS = "sync_success";
    private static final String WORK_ONCE_PREFIX = "mitt_sync_once_";
    private static final String WORK_PERIODIC_PREFIX = "mitt_sync_periodic_";

    public AttendanceSyncWorker(@NonNull Context context, @NonNull WorkerParameters params) {
        super(context, params);
    }

    @NonNull
    @Override
    public Result doWork() {
        Context ctx = getApplicationContext();
        Prefs prefs = new Prefs(ctx);
        if (!prefs.loggedIn()) {
            return Result.failure();
        }
        AttendanceRepository repo = AttendanceRepository.getInstance(ctx);
        try {
            boolean synced = repo.syncAllBlocking(null);
            Intent broadcast = new Intent(ACTION_SYNC_COMPLETED);
            broadcast.setPackage(ctx.getPackageName());
            broadcast.putExtra(EXTRA_SYNC_SUCCESS, synced);
            ctx.sendBroadcast(broadcast);
            if (!synced && repo.hasPendingUploadsBlocking()) {
                return Result.retry();
            }
            return Result.success();
        } catch (ApiClient.ApiException e) {
            if (e.status == 401) {
                Notices.cancel(ctx);
                prefs.clearLogin();
                return Result.failure();
            }
            return Result.retry();
        }
    }

    public static void enqueueImmediate(Context context) {
        Prefs prefs = new Prefs(context);
        if (!prefs.loggedIn()) return;
        String usn = prefs.usn();
        Constraints constraints = new Constraints.Builder()
                .setRequiredNetworkType(NetworkType.CONNECTED)
                .build();
        OneTimeWorkRequest req = new OneTimeWorkRequest.Builder(AttendanceSyncWorker.class)
                .setConstraints(constraints)
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 15, TimeUnit.SECONDS)
                .build();
        WorkManager.getInstance(context.getApplicationContext())
                .enqueueUniqueWork(WORK_ONCE_PREFIX + usn, ExistingWorkPolicy.REPLACE, req);
    }

    public static void schedulePeriodic(Context context) {
        Prefs prefs = new Prefs(context);
        if (!prefs.loggedIn()) return;
        String usn = prefs.usn();
        Constraints constraints = new Constraints.Builder()
                .setRequiredNetworkType(NetworkType.CONNECTED)
                .build();
        PeriodicWorkRequest req = new PeriodicWorkRequest.Builder(
                AttendanceSyncWorker.class, 15, TimeUnit.MINUTES)
                .setConstraints(constraints)
                .setBackoffCriteria(BackoffPolicy.EXPONENTIAL, 30, TimeUnit.SECONDS)
                .build();
        WorkManager.getInstance(context.getApplicationContext())
                .enqueueUniquePeriodicWork(WORK_PERIODIC_PREFIX + usn, ExistingPeriodicWorkPolicy.KEEP, req);
    }

    public static void cancelAll(Context context, String usn) {
        WorkManager wm = WorkManager.getInstance(context.getApplicationContext());
        if (usn != null && !usn.isEmpty()) {
            wm.cancelUniqueWork(WORK_ONCE_PREFIX + usn);
            wm.cancelUniqueWork(WORK_PERIODIC_PREFIX + usn);
        }
    }
}
