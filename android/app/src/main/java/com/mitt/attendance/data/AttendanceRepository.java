package com.mitt.attendance.data;

import android.content.ContentResolver;
import android.content.Context;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.Uri;

import com.mitt.attendance.ApiClient;
import com.mitt.attendance.AppCache;
import com.mitt.attendance.Format;
import com.mitt.attendance.Prefs;
import com.mitt.attendance.data.local.AbsenceRequestEntity;
import com.mitt.attendance.data.local.AppDatabase;
import com.mitt.attendance.data.local.AttendanceDao;
import com.mitt.attendance.data.local.AttendanceHistoryEntity;
import com.mitt.attendance.data.local.LeaveRequestEntity;
import com.mitt.attendance.data.local.MonthlySummaryEntity;
import com.mitt.attendance.data.local.NotificationEntity;
import com.mitt.attendance.data.local.PredictionSnapshotEntity;
import com.mitt.attendance.data.local.StudentProfileEntity;
import com.mitt.attendance.data.local.SubjectAttendanceEntity;
import com.mitt.attendance.data.local.SubmissionDao;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;

/**
 * Offline-first Repository:
 * - Room is the single source of truth for displaying synchronized student data immediately.
 * - FastAPI updates Room in the background whenever network + server are reachable.
 * - Offline submissions (absence explanations & leave certificates) are saved locally and queued
 *   for WorkManager synchronization.
 */
public final class AttendanceRepository {

    public interface DataCallback<T> {
        void onResult(T data);
    }

    public interface SyncCallback {
        void onSyncState(SyncState state, long lastSyncedAt, boolean authExpired);
    }

    public interface QueueCallback {
        void onQueued(boolean syncedImmediately, String message);

        void onError(String message);
    }

    public static final class DashboardSnapshot {
        public final StudentProfileEntity profile;
        public final List<SubjectAttendanceEntity> subjects;
        public final PredictionSnapshotEntity prediction;
        public final int unreadNotifications;
        public final int pendingLocalUploads;

        DashboardSnapshot(StudentProfileEntity profile, List<SubjectAttendanceEntity> subjects,
                          PredictionSnapshotEntity prediction, int unreadNotifications, int pendingLocalUploads) {
            this.profile = profile;
            this.subjects = subjects;
            this.prediction = prediction;
            this.unreadNotifications = unreadNotifications;
            this.pendingLocalUploads = pendingLocalUploads;
        }
    }

    public static final class SubjectDetailSnapshot {
        public final StudentProfileEntity profile;
        public final SubjectAttendanceEntity subject;
        public final List<AttendanceHistoryEntity> historyAsc;

        SubjectDetailSnapshot(StudentProfileEntity profile, SubjectAttendanceEntity subject,
                              List<AttendanceHistoryEntity> historyAsc) {
            this.profile = profile;
            this.subject = subject;
            this.historyAsc = historyAsc;
        }
    }

    public static final class AnalyticsSnapshot {
        public final DashboardSnapshot dashboard;
        public final List<AttendanceHistoryEntity> closedHistoryAsc;

        AnalyticsSnapshot(DashboardSnapshot dashboard, List<AttendanceHistoryEntity> closedHistoryAsc) {
            this.dashboard = dashboard;
            this.closedHistoryAsc = closedHistoryAsc;
        }
    }

    public static final class HistorySnapshot {
        public final List<MonthlySummaryEntity> months;
        public final String chosenMonth;
        public final List<AttendanceHistoryEntity> records;
        public final List<String> allSubjects;

        HistorySnapshot(List<MonthlySummaryEntity> months, String chosenMonth,
                        List<AttendanceHistoryEntity> records, List<String> allSubjects) {
            this.months = months;
            this.chosenMonth = chosenMonth;
            this.records = records;
            this.allSubjects = allSubjects;
        }
    }

    private static volatile AttendanceRepository INSTANCE;

    private final Context appContext;
    private final AppDatabase db;
    private final AttendanceDao attendanceDao;
    private final SubmissionDao submissionDao;
    private final Prefs prefs;
    private final Object syncLock = new Object();
    private volatile boolean syncInFlight = false;

    private AttendanceRepository(Context context) {
        this.appContext = context.getApplicationContext();
        this.db = AppDatabase.getInstance(appContext);
        this.attendanceDao = db.attendanceDao();
        this.submissionDao = db.submissionDao();
        this.prefs = new Prefs(appContext);
    }

    public static AttendanceRepository getInstance(Context context) {
        if (INSTANCE == null) {
            synchronized (AttendanceRepository.class) {
                if (INSTANCE == null) {
                    INSTANCE = new AttendanceRepository(context);
                }
            }
        }
        return INSTANCE;
    }

    private String usn() {
        String u = prefs.usn();
        return u == null ? "" : u;
    }

    public boolean isNetworkConnected() {
        ConnectivityManager cm = (ConnectivityManager) appContext.getSystemService(Context.CONNECTIVITY_SERVICE);
        if (cm == null) return false;
        Network network = cm.getActiveNetwork();
        if (network == null) return false;
        NetworkCapabilities caps = cm.getNetworkCapabilities(network);
        return caps != null && (caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)
                || caps.hasTransport(NetworkCapabilities.TRANSPORT_CELLULAR)
                || caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET));
    }

    // ---------------------------------------------------------------- Local Room Reads (Instant, Never Block UI)

    public void loadDashboardLocal(DataCallback<DashboardSnapshot> cb) {
        AppExecutors.disk().execute(() -> {
            String u = usn();
            StudentProfileEntity profile = u.isEmpty() ? null : attendanceDao.getProfile(u);
            List<SubjectAttendanceEntity> subjects = u.isEmpty() ? new ArrayList<>() : attendanceDao.getSubjects(u);
            PredictionSnapshotEntity pred = u.isEmpty() ? null : attendanceDao.getPrediction(u);
            int pendingUploads = u.isEmpty() ? 0
                    : submissionDao.getPendingAbsenceRequests(u).size()
                    + submissionDao.countPendingLeaveUploads(u);
            DashboardSnapshot snap = new DashboardSnapshot(
                    profile, subjects, pred, prefs.unreadCount(), pendingUploads);
            AppExecutors.main(() -> cb.onResult(snap));
        });
    }

    public void loadHistoryLocal(String requestedMonth, String statusFilter, String subjectFilter,
                                 String datePrefixFilter, DataCallback<HistorySnapshot> cb) {
        AppExecutors.disk().execute(() -> {
            String u = usn();
            List<MonthlySummaryEntity> months = u.isEmpty() ? new ArrayList<>() : attendanceDao.getMonthlySummaries(u);
            String chosen = requestedMonth;
            if ((chosen == null || chosen.isEmpty()) && !months.isEmpty()) {
                chosen = months.get(months.size() - 1).month;
            }
            List<AttendanceHistoryEntity> records;
            if (u.isEmpty()) {
                records = new ArrayList<>();
            } else if (datePrefixFilter != null && !datePrefixFilter.isEmpty()) {
                records = attendanceDao.queryHistory(u, safe(statusFilter), safe(subjectFilter), datePrefixFilter);
            } else if (chosen != null && !chosen.isEmpty()) {
                records = attendanceDao.queryHistory(u, safe(statusFilter), safe(subjectFilter), chosen);
            } else {
                records = attendanceDao.queryHistory(u, safe(statusFilter), safe(subjectFilter), "");
            }
            List<String> allSubjects = u.isEmpty() ? new ArrayList<>() : attendanceDao.getDistinctSubjectCodes(u);
            HistorySnapshot snap = new HistorySnapshot(months, chosen, records, allSubjects);
            AppExecutors.main(() -> cb.onResult(snap));
        });
    }

    public void loadRecordsLocal(String statusFilter, String subjectCodeFilter,
                                 DataCallback<List<AttendanceHistoryEntity>> cb) {
        AppExecutors.disk().execute(() -> {
            String u = usn();
            List<AttendanceHistoryEntity> rows = u.isEmpty()
                    ? new ArrayList<>()
                    : attendanceDao.queryHistory(u, safe(statusFilter), safe(subjectCodeFilter), "");
            AppExecutors.main(() -> cb.onResult(rows));
        });
    }

    public static final class ProfileStatsSnapshot {
        public final StudentProfileEntity profile;
        public final int subjectsCount;
        public final int historyCount;
        public final int notificationsCount;
        public final int pendingUploads;

        ProfileStatsSnapshot(StudentProfileEntity profile, int subjectsCount, int historyCount,
                             int notificationsCount, int pendingUploads) {
            this.profile = profile;
            this.subjectsCount = subjectsCount;
            this.historyCount = historyCount;
            this.notificationsCount = notificationsCount;
            this.pendingUploads = pendingUploads;
        }
    }

    public void loadProfileStatsLocal(DataCallback<ProfileStatsSnapshot> cb) {
        AppExecutors.disk().execute(() -> {
            String u = usn();
            StudentProfileEntity profile = u.isEmpty() ? null : attendanceDao.getProfile(u);
            int sCnt = u.isEmpty() ? 0 : attendanceDao.countSubjects(u);
            int hCnt = u.isEmpty() ? 0 : attendanceDao.countHistory(u);
            int nCnt = u.isEmpty() ? 0 : attendanceDao.countNotifications(u);
            int pCnt = u.isEmpty() ? 0
                    : submissionDao.getPendingAbsenceRequests(u).size()
                    + submissionDao.countPendingLeaveUploads(u);
            ProfileStatsSnapshot snap = new ProfileStatsSnapshot(profile, sCnt, hCnt, nCnt, pCnt);
            AppExecutors.main(() -> cb.onResult(snap));
        });
    }

    public void loadPredictionsLocal(DataCallback<DashboardSnapshot> cb) {
        loadDashboardLocal(cb);
    }

    public void loadSubjectDetailLocal(String subjectCode, DataCallback<SubjectDetailSnapshot> cb) {
        AppExecutors.disk().execute(() -> {
            String u = usn();
            StudentProfileEntity profile = u.isEmpty() ? null : attendanceDao.getProfile(u);
            SubjectAttendanceEntity subject = u.isEmpty() || subjectCode == null
                    ? null : attendanceDao.getSubjectByCode(u, subjectCode);
            List<AttendanceHistoryEntity> historyAsc = u.isEmpty() || subjectCode == null
                    ? new ArrayList<>() : attendanceDao.getClosedHistoryAsc(u, subjectCode);
            SubjectDetailSnapshot snap = new SubjectDetailSnapshot(profile, subject, historyAsc);
            AppExecutors.main(() -> cb.onResult(snap));
        });
    }

    public void loadAnalyticsLocal(DataCallback<AnalyticsSnapshot> cb) {
        AppExecutors.disk().execute(() -> {
            String u = usn();
            StudentProfileEntity profile = u.isEmpty() ? null : attendanceDao.getProfile(u);
            List<SubjectAttendanceEntity> subjects = u.isEmpty() ? new ArrayList<>() : attendanceDao.getSubjects(u);
            PredictionSnapshotEntity pred = u.isEmpty() ? null : attendanceDao.getPrediction(u);
            int pendingUploads = u.isEmpty() ? 0
                    : submissionDao.getPendingAbsenceRequests(u).size()
                    + submissionDao.countPendingLeaveUploads(u);
            List<AttendanceHistoryEntity> historyAsc = u.isEmpty()
                    ? new ArrayList<>() : attendanceDao.getClosedHistoryAsc(u, "");
            DashboardSnapshot dash = new DashboardSnapshot(
                    profile, subjects, pred, prefs.unreadCount(), pendingUploads);
            AnalyticsSnapshot snap = new AnalyticsSnapshot(dash, historyAsc);
            AppExecutors.main(() -> cb.onResult(snap));
        });
    }

    public void loadNotificationsLocal(DataCallback<List<NotificationEntity>> cb) {
        AppExecutors.disk().execute(() -> {
            String u = usn();
            List<NotificationEntity> items = u.isEmpty() ? new ArrayList<>() : attendanceDao.getNotifications(u);
            AppExecutors.main(() -> cb.onResult(items));
        });
    }

    public void loadAbsenceRequestsLocal(DataCallback<List<AbsenceRequestEntity>> cb) {
        AppExecutors.disk().execute(() -> {
            String u = usn();
            List<AbsenceRequestEntity> items = u.isEmpty() ? new ArrayList<>() : submissionDao.getAbsenceRequests(u);
            AppExecutors.main(() -> cb.onResult(items));
        });
    }

    public void loadLeaveRequestsLocal(DataCallback<List<LeaveRequestEntity>> cb) {
        AppExecutors.disk().execute(() -> {
            String u = usn();
            List<LeaveRequestEntity> items = u.isEmpty() ? new ArrayList<>() : submissionDao.getLeaveRequests(u);
            AppExecutors.main(() -> cb.onResult(items));
        });
    }

    // ---------------------------------------------------------------- Background Sync (Non-blocking)

    public void syncNow(String monthToInclude, SyncCallback cb) {
        if (!prefs.loggedIn()) return;
        if (!isNetworkConnected()) {
            if (cb != null) AppExecutors.main(() -> cb.onSyncState(SyncState.OFFLINE, prefs.lastSyncAt(), false));
            return;
        }
        if (syncInFlight) {
            if (cb != null) AppExecutors.main(() -> cb.onSyncState(SyncState.SYNCING, prefs.lastSyncAt(), false));
            return;
        }
        if (cb != null) AppExecutors.main(() -> cb.onSyncState(SyncState.SYNCING, prefs.lastSyncAt(), false));
        AppExecutors.network().execute(() -> {
            try {
                boolean ok = syncAllBlocking(monthToInclude);
                long ts = prefs.lastSyncAt();
                SyncState state = ok ? SyncState.ONLINE : SyncState.OFFLINE;
                if (!ok) {
                    AttendanceSyncWorker.enqueueImmediate(appContext);
                }
                if (cb != null) AppExecutors.main(() -> cb.onSyncState(state, ts, false));
            } catch (ApiClient.ApiException e) {
                boolean expired = e.status == 401;
                if (expired) {
                    AppExecutors.main(() -> {
                        if (cb != null) cb.onSyncState(SyncState.OFFLINE, prefs.lastSyncAt(), true);
                    });
                } else {
                    if (cb != null) AppExecutors.main(() -> cb.onSyncState(SyncState.OFFLINE, prefs.lastSyncAt(), false));
                }
            }
        });
    }

    public boolean hasPendingUploadsBlocking() {
        String u = usn();
        if (u.isEmpty()) return false;
        return !submissionDao.getPendingAbsenceRequests(u).isEmpty()
                || submissionDao.countPendingLeaveUploads(u) > 0;
    }

    /**
     * Synchronizes queued offline submissions first, then pulls updated summary, history,
     * attendance records, notifications, absence requests, and leave requests into Room.
     */
    public boolean syncAllBlocking(String specificMonth) throws ApiClient.ApiException {
        synchronized (syncLock) {
            if (!prefs.loggedIn()) return false;
            String u = usn();
            String token = prefs.token();
            if (u.isEmpty() || token == null) return false;
            syncInFlight = true;
            try {
                ApiClient client = new ApiClient(prefs.serverUrl(), token);
                if (!isNetworkConnected() || !client.isServerReachable()) {
                    return false;
                }

                // 1. Flush queued offline absence explanations & leave certificates first
                flushPendingAbsenceRequests(client, u);
                flushPendingLeaveRequests(client, u);

                // 2. Pull summary (profile, overall, subjects, predictions, patterns)
                JSONObject summary = client.getSync("/me/summary", null);
                saveSummaryToRoom(u, summary);
                AppCache.put(appContext, AppCache.KEY_SUMMARY, summary);

                // 3. Pull history (monthly summaries + latest/requested month classes)
                Map<String, String> hQuery = new HashMap<>();
                if (specificMonth != null && !specificMonth.isEmpty()) {
                    hQuery.put("month", specificMonth);
                }
                JSONObject history = client.getSync("/me/history", hQuery);
                saveHistoryToRoom(u, history);

                // 4. Pull ALL paginated class records (so full semester history works offline)
                int page = 1;
                int total = Integer.MAX_VALUE;
                int fetched = 0;
                while (fetched < total && page <= 25) {
                    Map<String, String> rQuery = new HashMap<>();
                    rQuery.put("page", String.valueOf(page));
                    rQuery.put("page_size", "200");
                    JSONObject recordsRes = client.getSync("/attendance", rQuery);
                    JSONArray batch = recordsRes.optJSONArray("items");
                    if (batch == null || batch.length() == 0) break;
                    saveRecordsToRoom(u, batch);
                    fetched += batch.length();
                    total = recordsRes.optInt("total", fetched);
                    if (batch.length() < 200) break;
                    page++;
                }

                // 5. Pull notifications
                JSONObject noticesRes = client.getSync("/me/notifications", null);
                saveNotificationsToRoom(u, noticesRes);
                AppCache.put(appContext, AppCache.KEY_NOTIFICATIONS, noticesRes);

                // 6. Pull synced absence requests & leave certificates
                Map<String, String> listQ = new HashMap<>();
                listQ.put("page_size", "200");
                JSONObject reqRes = client.getSync("/absence-requests", listQ);
                saveAbsenceRequestsToRoom(u, reqRes.optJSONArray("items"));

                JSONObject leaveRes = client.getSync("/leaves", listQ);
                saveLeaveRequestsToRoom(u, leaveRes.optJSONArray("items"));

                long now = System.currentTimeMillis();
                prefs.setLastSyncAt(now);
                return true;
            } finally {
                syncInFlight = false;
            }
        }
    }

    private void flushPendingAbsenceRequests(ApiClient client, String u) throws ApiClient.ApiException {
        List<AbsenceRequestEntity> pending = submissionDao.getPendingAbsenceRequests(u);
        for (AbsenceRequestEntity item : pending) {
            Map<String, String> fields = new LinkedHashMap<>();
            fields.put("attendance_id", String.valueOf(item.attendanceId));
            fields.put("reason", item.reason);
            File f = item.attachmentLocalPath == null ? null : new File(item.attachmentLocalPath);
            try {
                client.postMultipartFileSync("/absence-requests", fields, "attachment", f, item.attachmentName);
                submissionDao.deleteAbsenceRequestById(item.localId);
                deleteQuietly(f);
            } catch (ApiClient.ApiException e) {
                if (e.status == 401) throw e;
                if (e.status >= 400 && e.status < 500) {
                    // Server permanently rejected (e.g., 409 duplicate or 422 invalid) - do not retry forever
                    item.syncState = AbsenceRequestEntity.SYNC_FAILED;
                    item.status = "rejected";
                    item.lastError = e.getMessage();
                    item.reviewNote = e.getMessage();
                    submissionDao.upsertAbsenceRequest(item);
                    deleteQuietly(f);
                } else {
                    throw e; // Transient / unreachable -> retry later
                }
            }
        }
    }

    private void flushPendingLeaveRequests(ApiClient client, String u) throws ApiClient.ApiException {
        List<LeaveRequestEntity> pending = submissionDao.getPendingLeaveRequests(u);
        for (LeaveRequestEntity item : pending) {
            Map<String, String> fields = new LinkedHashMap<>();
            fields.put("start_date", item.startDate);
            fields.put("end_date", item.endDate);
            fields.put("reason", item.reason);
            File f = item.fileLocalPath == null ? null : new File(item.fileLocalPath);
            try {
                client.postMultipartFileSync("/leaves", fields, "certificate", f, item.fileName);
                submissionDao.deleteLeaveRequestById(item.localId);
                deleteQuietly(f);
            } catch (ApiClient.ApiException e) {
                if (e.status == 401) throw e;
                if (e.status >= 400 && e.status < 500) {
                    item.syncState = LeaveRequestEntity.SYNC_FAILED;
                    item.status = "rejected";
                    item.stage = "Sync failed";
                    item.lastError = e.getMessage();
                    item.reviewNote = e.getMessage();
                    submissionDao.upsertLeaveRequest(item);
                    deleteQuietly(f);
                } else {
                    throw e;
                }
            }
        }
    }

    // ---------------------------------------------------------------- Offline Draft Queuing

    public File copyUriToPendingFile(ContentResolver resolver, Uri uri, String fileName)
            throws IOException, ApiClient.ApiException {
        if (uri == null) return null;
        File dir = new File(appContext.getFilesDir(), "pending_uploads");
        if (!dir.exists() && !dir.mkdirs()) {
            throw new IOException("Cannot prepare local upload folder");
        }
        String safeName = (fileName == null ? "attachment" : fileName).replaceAll("[^A-Za-z0-9._-]", "_");
        File dest = new File(dir, UUID.randomUUID().toString() + "_" + safeName);
        try (InputStream in = resolver.openInputStream(uri);
             FileOutputStream out = new FileOutputStream(dest)) {
            if (in == null) throw new ApiClient.ApiException(0, "Could not open the selected file");
            byte[] buf = new byte[8192];
            long total = 0;
            int n;
            while ((n = in.read(buf)) > 0) {
                total += n;
                if (total > ApiClient.MAX_UPLOAD_BYTES) {
                    deleteQuietly(dest);
                    throw new ApiClient.ApiException(413, "The file is larger than 5 MB");
                }
                out.write(buf, 0, n);
            }
        }
        return dest;
    }

    public void queueAbsenceRequest(int attendanceId, String subjectText, String dateText,
                                    String reason, File localAttachment, String attachmentName,
                                    QueueCallback cb) {
        AppExecutors.disk().execute(() -> {
            String u = usn();
            if (u.isEmpty()) {
                AppExecutors.main(() -> cb.onError("Please sign in again."));
                return;
            }
            if (submissionDao.hasOpenAbsenceForAttendance(u, attendanceId) > 0) {
                deleteQuietly(localAttachment);
                AppExecutors.main(() -> cb.onError("An absence explanation for this class is already submitted or queued."));
                return;
            }
            AbsenceRequestEntity entity = new AbsenceRequestEntity();
            entity.localId = "local_abs_" + UUID.randomUUID().toString();
            entity.ownerUsn = u;
            entity.attendanceId = attendanceId;
            String code = subjectText != null && subjectText.contains("·")
                    ? subjectText.split("·")[0].trim() : safe(subjectText);
            String name = subjectText != null && subjectText.contains("·") && subjectText.split("·").length > 1
                    ? subjectText.split("·", 2)[1].trim() : "";
            entity.subjectCode = code;
            entity.subjectName = name;
            entity.sessionDate = safe(dateText);
            entity.reason = reason;
            entity.hasAttachment = localAttachment != null;
            entity.attachmentName = attachmentName;
            entity.attachmentLocalPath = localAttachment == null ? null : localAttachment.getAbsolutePath();
            entity.status = "pending_sync";
            entity.createdAt = String.valueOf(System.currentTimeMillis());
            entity.syncState = AbsenceRequestEntity.SYNC_PENDING;

            submissionDao.upsertAbsenceRequest(entity);
            attendanceDao.updateHistoryRequestStatus(u, attendanceId, "pending_sync");

            // Attempt immediate sync if server reachable; otherwise schedule WorkManager
            try {
                if (isNetworkConnected()) {
                    ApiClient client = new ApiClient(prefs.serverUrl(), prefs.token());
                    if (client.isServerReachable()) {
                        flushPendingAbsenceRequests(client, u);
                        boolean stillFailed = false;
                        for (AbsenceRequestEntity row : submissionDao.getAbsenceRequests(u)) {
                            if (entity.localId.equals(row.localId)
                                    && AbsenceRequestEntity.SYNC_FAILED.equals(row.syncState)) {
                                stillFailed = true;
                                String err = row.lastError;
                                submissionDao.deleteAbsenceRequestById(row.localId);
                                attendanceDao.updateHistoryRequestStatus(u, attendanceId, null);
                                AppExecutors.main(() -> cb.onError(err != null ? err : "Server rejected submission."));
                                return;
                            }
                        }
                        if (!stillFailed) {
                            syncAllBlocking(null);
                            AppExecutors.main(() -> cb.onQueued(true, "Reason sent. Your faculty will review it."));
                            return;
                        }
                    }
                }
            } catch (ApiClient.ApiException e) {
                if (e.status == 401) {
                    AppExecutors.main(() -> cb.onError("Your session has expired. Please log in again."));
                    return;
                }
            }
            AttendanceSyncWorker.enqueueImmediate(appContext);
            AppExecutors.main(() -> cb.onQueued(false,
                    "Saved offline. It will sync automatically when connected."));
        });
    }

    public void queueLeaveRequest(String startDate, String endDate, int days, String reason,
                                  File localCertificate, String fileName, QueueCallback cb) {
        AppExecutors.disk().execute(() -> {
            String u = usn();
            if (u.isEmpty()) {
                AppExecutors.main(() -> cb.onError("Please sign in again."));
                return;
            }
            // Prevent duplicate overlapping queued or approved leaves locally
            for (LeaveRequestEntity existing : submissionDao.getLeaveRequests(u)) {
                if ("pending_sync".equals(existing.status)
                        || "pending".equals(existing.status)
                        || "approved".equals(existing.status)) {
                    if (existing.startDate != null && existing.endDate != null
                            && existing.startDate.compareTo(endDate) <= 0
                            && existing.endDate.compareTo(startDate) >= 0) {
                        deleteQuietly(localCertificate);
                        AppExecutors.main(() -> cb.onError("You already have a leave covering those dates ("
                                + Format.dateRange(existing.startDate, existing.endDate) + ")."));
                        return;
                    }
                }
            }
            LeaveRequestEntity entity = new LeaveRequestEntity();
            entity.localId = "local_lv_" + UUID.randomUUID().toString();
            entity.ownerUsn = u;
            entity.startDate = startDate;
            entity.endDate = endDate;
            entity.days = days;
            entity.reason = reason;
            entity.fileName = fileName;
            entity.fileLocalPath = localCertificate == null ? null : localCertificate.getAbsolutePath();
            entity.status = "pending_sync";
            entity.stage = "Waiting to sync";
            entity.classesCovered = 0;
            entity.correctedCount = 0;
            entity.createdAt = String.valueOf(System.currentTimeMillis());
            entity.syncState = LeaveRequestEntity.SYNC_PENDING;

            submissionDao.upsertLeaveRequest(entity);

            try {
                if (isNetworkConnected()) {
                    ApiClient client = new ApiClient(prefs.serverUrl(), prefs.token());
                    if (client.isServerReachable()) {
                        flushPendingLeaveRequests(client, u);
                        for (LeaveRequestEntity row : submissionDao.getLeaveRequests(u)) {
                            if (entity.localId.equals(row.localId)
                                    && LeaveRequestEntity.SYNC_FAILED.equals(row.syncState)) {
                                String err = row.lastError;
                                submissionDao.deleteLeaveRequestById(row.localId);
                                AppExecutors.main(() -> cb.onError(err != null ? err : "Server rejected leave certificate."));
                                return;
                            }
                        }
                        syncAllBlocking(null);
                        AppExecutors.main(() -> cb.onQueued(true,
                                "Certificate sent. It is checked automatically and then reviewed by the HOD."));
                        return;
                    }
                }
            } catch (ApiClient.ApiException e) {
                if (e.status == 401) {
                    AppExecutors.main(() -> cb.onError("Your session has expired. Please log in again."));
                    return;
                }
            }
            AttendanceSyncWorker.enqueueImmediate(appContext);
            AppExecutors.main(() -> cb.onQueued(false,
                    "Leave saved offline. It will upload automatically when connected."));
        });
    }

    public void markNotificationsSeenIfOnline() {
        if (!prefs.loggedIn() || !isNetworkConnected()) return;
        prefs.setUnreadCount(0);
        AppExecutors.network().execute(() -> {
            try {
                ApiClient client = new ApiClient(prefs.serverUrl(), prefs.token());
                if (client.isServerReachable()) {
                    client.getSync("/me/notifications", null);
                    // Use existing POST helper
                    client.postJson("/me/notifications/seen", new JSONObject(), new ApiClient.Callback() {
                        @Override
                        public void onSuccess(JSONObject result) {
                            prefs.setUnreadCount(0);
                        }

                        @Override
                        public void onError(ApiClient.ApiException error) {
                        }
                    });
                }
            } catch (ApiClient.ApiException ignored) {
            }
        });
    }

    // ---------------------------------------------------------------- Logout & Privacy Wipe

    public void clearSessionAndUserData(Runnable onDone) {
        String activeUsn = prefs.usn();
        AttendanceSyncWorker.cancelAll(appContext, activeUsn);
        prefs.clearLogin();
        AppExecutors.disk().execute(() -> {
            if (activeUsn != null && !activeUsn.isEmpty()) {
                attendanceDao.clearUserAttendanceData(activeUsn);
                submissionDao.deleteAllAbsenceRequestsForUser(activeUsn);
                submissionDao.deleteAllLeaveRequestsForUser(activeUsn);
            }
            db.clearAllTables();
            File dir = new File(appContext.getFilesDir(), "pending_uploads");
            if (dir.exists()) {
                File[] files = dir.listFiles();
                if (files != null) {
                    for (File f : files) deleteQuietly(f);
                }
            }
            if (onDone != null) AppExecutors.main(onDone);
        });
    }

    // ---------------------------------------------------------------- JSON -> Room Mappers

    private void saveSummaryToRoom(String u, JSONObject r) {
        long now = System.currentTimeMillis();
        JSONObject o = r.optJSONObject("overall");
        JSONObject model = r.optJSONObject("model");
        JSONObject pat = r.optJSONObject("patterns");
        JSONArray subjectsArr = r.optJSONArray("subjects");

        int present = 0, absent = 0, excused = 0;
        List<SubjectAttendanceEntity> subjectEntities = new ArrayList<>();
        if (subjectsArr != null) {
            for (int i = 0; i < subjectsArr.length(); i++) {
                JSONObject s = subjectsArr.optJSONObject(i);
                present += s.optInt("present");
                absent += s.optInt("absent");
                excused += s.optInt("excused");

                SubjectAttendanceEntity se = new SubjectAttendanceEntity();
                se.ownerUsn = u;
                se.subjectId = s.optInt("subject_id");
                se.code = s.optString("code");
                se.name = s.optString("name");
                se.facultyName = s.isNull("faculty_name") ? null : s.optString("faculty_name");
                se.plannedSessions = s.optInt("planned_sessions");
                se.present = s.optInt("present");
                se.absent = s.optInt("absent");
                se.excused = s.optInt("excused");
                se.held = s.optInt("held");
                se.attended = s.optInt("attended");
                se.remainingSessions = s.optInt("remaining_sessions");
                se.consecutiveAbsences = s.optInt("consecutive_absences");
                se.percent = optDouble(s, "percent");
                se.projectedPercent = optDouble(s, "projected_percent");
                se.maxPossiblePercent = optDouble(s, "max_possible_percent");
                se.shortageProbability = optDouble(s, "shortage_probability");
                se.mlPredictedPercent = optDouble(s, "ml_predicted_percent");
                se.classesNeeded = optInt(s, "classes_needed");
                se.canMiss = optInt(s, "can_miss");
                se.riskLevel = s.optString("risk_level", "unknown");
                subjectEntities.add(se);
            }
        }

        StudentProfileEntity p = new StudentProfileEntity();
        p.ownerUsn = u;
        p.studentId = r.optInt("student_id");
        p.fullName = r.optString("full_name", prefs.fullName());
        p.department = r.optString("department");
        p.semester = r.optInt("semester");
        p.section = r.optString("section");
        p.email = r.isNull("email") ? null : r.optString("email");
        p.threshold = r.optDouble("threshold", 75.0);
        p.pendingRequests = r.optInt("pending_requests", 0);
        if (o != null) {
            p.overallHeld = o.optInt("held");
            p.overallAttended = o.optInt("attended");
            p.overallPresent = o.has("present") ? o.optInt("present") : present;
            p.overallAbsent = o.has("absent") ? o.optInt("absent") : absent;
            p.overallExcused = o.has("excused") ? o.optInt("excused") : excused;
            p.overallRemaining = o.optInt("remaining_sessions");
            p.overallConsecAbsences = o.optInt("consecutive_absences");
            p.overallPercent = optDouble(o, "percent");
            p.overallProjectedPercent = optDouble(o, "projected_percent");
            p.overallMaxPossiblePercent = optDouble(o, "max_possible_percent");
            p.overallShortageProb = optDouble(o, "shortage_probability");
            p.overallMlPredictedPercent = optDouble(o, "ml_predicted_percent");
            p.overallRecentRate = optDouble(o, "recent_rate");
            p.overallClassesNeeded = optInt(o, "classes_needed");
            p.overallCanMiss = optInt(o, "can_miss");
            p.overallRiskLevel = o.optString("risk_level", "unknown");
        }
        if (model != null) {
            p.modelAvailable = model.optBoolean("available");
            p.modelChosenName = model.isNull("chosen_name") ? null : model.optString("chosen_name");
            p.modelSynthetic = model.optBoolean("synthetic");
        }
        p.patternsJson = pat == null ? "{}" : pat.toString();
        p.lastSyncedAt = now;

        PredictionSnapshotEntity pred = new PredictionSnapshotEntity();
        pred.ownerUsn = u;
        pred.generatedAt = now;
        pred.threshold = p.threshold;
        pred.currentPercent = p.overallPercent;
        pred.maxPossiblePercent = p.overallMaxPossiblePercent;
        pred.projectedPercent = p.overallProjectedPercent;
        pred.mlPredictedPercent = p.overallMlPredictedPercent;
        pred.shortageProbability = p.overallShortageProb;
        pred.riskLevel = p.overallRiskLevel;
        pred.classesNeeded = p.overallClassesNeeded;
        pred.canMiss = p.overallCanMiss;
        pred.modelAvailable = p.modelAvailable;
        pred.modelChosenName = p.modelChosenName;
        pred.modelSynthetic = p.modelSynthetic;
        pred.subjectsJson = subjectsArr == null ? "[]" : subjectsArr.toString();
        pred.patternsJson = p.patternsJson;

        attendanceDao.upsertProfile(p);
        attendanceDao.replaceSubjects(u, subjectEntities);
        attendanceDao.upsertPrediction(pred);
    }

    private void saveHistoryToRoom(String u, JSONObject r) {
        long now = System.currentTimeMillis();
        JSONArray monthsArr = r.optJSONArray("months");
        List<MonthlySummaryEntity> monthEntities = new ArrayList<>();
        if (monthsArr != null) {
            for (int i = 0; i < monthsArr.length(); i++) {
                JSONObject m = monthsArr.optJSONObject(i);
                MonthlySummaryEntity me = new MonthlySummaryEntity();
                me.ownerUsn = u;
                me.month = m.optString("month");
                me.label = m.optString("label");
                me.present = m.optInt("present");
                me.absent = m.optInt("absent");
                me.excused = m.optInt("excused");
                me.classes = m.optInt("classes");
                me.percent = optDouble(m, "percent");
                me.lastSyncedAt = now;
                if (!me.month.isEmpty()) monthEntities.add(me);
            }
        }
        attendanceDao.replaceMonthlySummaries(u, monthEntities);

        JSONArray daysArr = r.optJSONArray("days");
        List<AttendanceHistoryEntity> historyItems = new ArrayList<>();
        if (daysArr != null) {
            for (int i = 0; i < daysArr.length(); i++) {
                JSONObject d = daysArr.optJSONObject(i);
                String dateStr = d.optString("date");
                String weekday = d.optString("weekday");
                JSONArray classes = d.optJSONArray("classes");
                for (int j = 0; classes != null && j < classes.length(); j++) {
                    JSONObject c = classes.optJSONObject(j);
                    AttendanceHistoryEntity he = new AttendanceHistoryEntity();
                    he.ownerUsn = u;
                    he.attendanceId = c.optInt("attendance_id");
                    he.sessionId = c.optInt("session_id");
                    he.sessionDate = dateStr;
                    he.startTime = c.optString("start_time");
                    he.sessionStatus = "closed";
                    he.subjectCode = c.optString("code");
                    he.subjectName = c.optString("name");
                    he.facultyName = c.isNull("faculty_name") ? null : c.optString("faculty_name");
                    he.sessionTopic = c.isNull("topic") ? null : c.optString("topic");
                    he.status = c.optString("status");
                    he.method = c.optString("method");
                    he.weekday = weekday;
                    historyItems.add(he);
                }
            }
        }
        if (!historyItems.isEmpty()) {
            attendanceDao.upsertHistory(historyItems);
        }
    }

    private void saveRecordsToRoom(String u, JSONArray arr) {
        if (arr == null) return;
        List<AttendanceHistoryEntity> list = new ArrayList<>();
        for (int i = 0; i < arr.length(); i++) {
            JSONObject r = arr.optJSONObject(i);
            AttendanceHistoryEntity he = new AttendanceHistoryEntity();
            he.ownerUsn = u;
            he.attendanceId = r.optInt("id");
            he.sessionId = r.optInt("session_id");
            he.sessionDate = r.optString("session_date");
            he.startTime = r.optString("start_time");
            he.sessionStatus = r.optString("session_status");
            he.subjectCode = r.optString("subject_code");
            he.subjectName = r.optString("subject_name");
            he.facultyName = r.isNull("faculty_name") ? null : r.optString("faculty_name");
            he.sessionTopic = r.isNull("topic") ? null : r.optString("topic");
            he.status = r.optString("status");
            he.method = r.optString("method");
            he.confidence = optDouble(r, "confidence");
            he.absenceRequestStatus = r.isNull("absence_request_status") ? null : r.optString("absence_request_status");
            list.add(he);
        }
        if (!list.isEmpty()) {
            attendanceDao.upsertHistory(list);
        }
        // Re-apply pending local absence status so offline drafts keep showing "pending_sync"
        for (AbsenceRequestEntity pending : submissionDao.getPendingAbsenceRequests(u)) {
            attendanceDao.updateHistoryRequestStatus(u, pending.attendanceId, "pending_sync");
        }
    }

    private void saveNotificationsToRoom(String u, JSONObject res) {
        prefs.setUnreadCount(res.optInt("unread", 0));
        JSONArray arr = res.optJSONArray("items");
        List<NotificationEntity> list = new ArrayList<>();
        if (arr != null) {
            for (int i = 0; i < arr.length(); i++) {
                JSONObject o = arr.optJSONObject(i);
                NotificationEntity ne = new NotificationEntity();
                ne.ownerUsn = u;
                ne.noticeId = o.optString("id");
                ne.kind = o.optString("kind");
                ne.title = o.optString("title");
                ne.body = o.optString("body");
                ne.fromAuthor = o.has("from") && !o.isNull("from") ? o.optString("from") : null;
                ne.createdAt = o.optString("created_at");
                ne.important = o.optBoolean("important");
                if (!ne.noticeId.isEmpty()) list.add(ne);
            }
        }
        attendanceDao.replaceNotifications(u, list);
    }

    private void saveAbsenceRequestsToRoom(String u, JSONArray arr) {
        if (arr == null) return;
        List<AbsenceRequestEntity> list = new ArrayList<>();
        for (int i = 0; i < arr.length(); i++) {
            JSONObject r = arr.optJSONObject(i);
            AbsenceRequestEntity e = new AbsenceRequestEntity();
            int id = r.optInt("id");
            e.localId = "srv_abs_" + id;
            e.ownerUsn = u;
            e.serverId = id;
            e.attendanceId = r.optInt("attendance_id");
            e.subjectCode = r.optString("subject_code");
            e.subjectName = r.optString("subject_name");
            e.sessionDate = r.optString("session_date");
            e.reason = r.optString("reason");
            e.hasAttachment = r.optBoolean("has_attachment");
            e.attachmentName = r.isNull("attachment_name") ? null : r.optString("attachment_name");
            e.status = r.optString("status");
            e.reviewNote = r.isNull("review_note") ? null : r.optString("review_note");
            e.reviewerName = r.isNull("reviewer_name") ? null : r.optString("reviewer_name");
            e.createdAt = r.optString("created_at");
            e.syncState = AbsenceRequestEntity.SYNC_SYNCED;
            list.add(e);
        }
        submissionDao.replaceSyncedAbsenceRequests(u, list);
    }

    private void saveLeaveRequestsToRoom(String u, JSONArray arr) {
        if (arr == null) return;
        List<LeaveRequestEntity> list = new ArrayList<>();
        for (int i = 0; i < arr.length(); i++) {
            JSONObject r = arr.optJSONObject(i);
            LeaveRequestEntity e = new LeaveRequestEntity();
            int id = r.optInt("id");
            e.localId = "srv_lv_" + id;
            e.ownerUsn = u;
            e.serverId = id;
            e.startDate = r.optString("start_date");
            e.endDate = r.optString("end_date");
            e.days = r.optInt("days");
            e.reason = r.optString("reason");
            e.fileName = r.optString("file_name");
            e.status = r.optString("status");
            e.stage = r.optString("stage");
            e.classesCovered = r.optInt("classes_covered");
            e.classesToExcuse = optInt(r, "classes_to_excuse");
            e.correctedCount = r.optInt("corrected_count");
            e.reviewNote = r.isNull("review_note") ? null : r.optString("review_note");
            e.createdAt = r.optString("created_at");
            e.syncState = LeaveRequestEntity.SYNC_SYNCED;
            list.add(e);
        }
        submissionDao.replaceSyncedLeaveRequests(u, list);
    }

    private static Double optDouble(JSONObject o, String key) {
        return o == null || o.isNull(key) ? null : o.optDouble(key);
    }

    private static Integer optInt(JSONObject o, String key) {
        return o == null || o.isNull(key) ? null : o.optInt(key);
    }

    private static String safe(String s) {
        return s == null ? "" : s;
    }

    private static void deleteQuietly(File f) {
        if (f != null && f.exists()) {
            //noinspection ResultOfMethodCallIgnored
            f.delete();
        }
    }
}
