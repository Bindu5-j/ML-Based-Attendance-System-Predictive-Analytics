package com.mitt.attendance.data.local;

import androidx.room.Dao;
import androidx.room.Insert;
import androidx.room.OnConflictStrategy;
import androidx.room.Query;
import androidx.room.Transaction;

import java.util.List;

@Dao
public abstract class AttendanceDao {

    // ---------------------------------------------------------------- Profile & Overall
    @Query("SELECT * FROM student_profile WHERE ownerUsn = :usn LIMIT 1")
    public abstract StudentProfileEntity getProfile(String usn);

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    public abstract void upsertProfile(StudentProfileEntity profile);

    // ---------------------------------------------------------------- Subjects
    @Query("SELECT * FROM subject_attendance WHERE ownerUsn = :usn ORDER BY code ASC")
    public abstract List<SubjectAttendanceEntity> getSubjects(String usn);

    @Query("SELECT * FROM subject_attendance WHERE ownerUsn = :usn AND subjectId = :subjectId LIMIT 1")
    public abstract SubjectAttendanceEntity getSubjectById(String usn, int subjectId);

    @Query("SELECT * FROM subject_attendance WHERE ownerUsn = :usn AND code = :code LIMIT 1")
    public abstract SubjectAttendanceEntity getSubjectByCode(String usn, String code);

    @Query("DELETE FROM subject_attendance WHERE ownerUsn = :usn")
    public abstract void deleteSubjectsForUser(String usn);

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    public abstract void insertSubjects(List<SubjectAttendanceEntity> subjects);

    @Transaction
    public void replaceSubjects(String usn, List<SubjectAttendanceEntity> subjects) {
        deleteSubjectsForUser(usn);
        if (subjects != null && !subjects.isEmpty()) {
            insertSubjects(subjects);
        }
    }

    // ---------------------------------------------------------------- Predictions
    @Query("SELECT * FROM prediction_snapshot WHERE ownerUsn = :usn LIMIT 1")
    public abstract PredictionSnapshotEntity getPrediction(String usn);

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    public abstract void upsertPrediction(PredictionSnapshotEntity prediction);

    // ---------------------------------------------------------------- Monthly Summaries
    @Query("SELECT * FROM monthly_summary WHERE ownerUsn = :usn ORDER BY month ASC")
    public abstract List<MonthlySummaryEntity> getMonthlySummaries(String usn);

    @Query("DELETE FROM monthly_summary WHERE ownerUsn = :usn")
    public abstract void deleteMonthlySummariesForUser(String usn);

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    public abstract void insertMonthlySummaries(List<MonthlySummaryEntity> months);

    @Transaction
    public void replaceMonthlySummaries(String usn, List<MonthlySummaryEntity> months) {
        deleteMonthlySummariesForUser(usn);
        if (months != null && !months.isEmpty()) {
            insertMonthlySummaries(months);
        }
    }

    // ---------------------------------------------------------------- Attendance History / Records
    @Query("SELECT * FROM attendance_history WHERE ownerUsn = :usn "
            + "AND (:status = '' OR status = :status) "
            + "AND (:subjectCode = '' OR subjectCode = :subjectCode) "
            + "AND (:datePrefix = '' OR sessionDate LIKE :datePrefix || '%') "
            + "ORDER BY sessionDate DESC, startTime DESC, attendanceId DESC")
    public abstract List<AttendanceHistoryEntity> queryHistory(
            String usn, String status, String subjectCode, String datePrefix);

    @Query("SELECT * FROM attendance_history WHERE ownerUsn = :usn AND sessionDate LIKE :monthPrefix || '%' "
            + "AND (sessionStatus IS NULL OR sessionStatus = 'closed') "
            + "ORDER BY sessionDate DESC, startTime ASC")
    public abstract List<AttendanceHistoryEntity> getClosedHistoryForMonth(String usn, String monthPrefix);

    @Query("SELECT * FROM attendance_history WHERE ownerUsn = :usn "
            + "AND (:subjectCode = '' OR subjectCode = :subjectCode) "
            + "AND (sessionStatus IS NULL OR sessionStatus = 'closed') "
            + "ORDER BY sessionDate ASC, startTime ASC, attendanceId ASC")
    public abstract List<AttendanceHistoryEntity> getClosedHistoryAsc(String usn, String subjectCode);

    @Query("SELECT DISTINCT subjectCode FROM attendance_history WHERE ownerUsn = :usn ORDER BY subjectCode ASC")
    public abstract List<String> getDistinctSubjectCodes(String usn);

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    public abstract void upsertHistory(List<AttendanceHistoryEntity> items);

    @Query("DELETE FROM attendance_history WHERE ownerUsn = :usn")
    public abstract void deleteHistoryForUser(String usn);

    @Query("UPDATE attendance_history SET absenceRequestStatus = :reqStatus WHERE ownerUsn = :usn AND attendanceId = :attendanceId")
    public abstract void updateHistoryRequestStatus(String usn, int attendanceId, String reqStatus);

    @Transaction
    public void replaceHistory(String usn, List<AttendanceHistoryEntity> items) {
        deleteHistoryForUser(usn);
        if (items != null && !items.isEmpty()) {
            upsertHistory(items);
        }
    }

    // ---------------------------------------------------------------- Notifications
    @Query("SELECT * FROM notifications WHERE ownerUsn = :usn ORDER BY createdAt DESC, noticeId DESC")
    public abstract List<NotificationEntity> getNotifications(String usn);

    @Query("DELETE FROM notifications WHERE ownerUsn = :usn")
    public abstract void deleteNotificationsForUser(String usn);

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    public abstract void insertNotifications(List<NotificationEntity> items);

    @Transaction
    public void replaceNotifications(String usn, List<NotificationEntity> items) {
        deleteNotificationsForUser(usn);
        if (items != null && !items.isEmpty()) {
            insertNotifications(items);
        }
    }

    // ---------------------------------------------------------------- Privacy / Account Isolation
    @Transaction
    public void clearUserAttendanceData(String usn) {
        deleteSubjectsForUser(usn);
        deleteMonthlySummariesForUser(usn);
        deleteHistoryForUser(usn);
        deleteNotificationsForUser(usn);
        deleteProfileForUser(usn);
        deletePredictionForUser(usn);
    }

    @Query("DELETE FROM student_profile WHERE ownerUsn = :usn")
    public abstract void deleteProfileForUser(String usn);

    @Query("DELETE FROM prediction_snapshot WHERE ownerUsn = :usn")
    public abstract void deletePredictionForUser(String usn);

    @Query("SELECT COUNT(*) FROM subject_attendance WHERE ownerUsn = :usn")
    public abstract int countSubjects(String usn);

    @Query("SELECT COUNT(*) FROM attendance_history WHERE ownerUsn = :usn")
    public abstract int countHistory(String usn);

    @Query("SELECT COUNT(*) FROM notifications WHERE ownerUsn = :usn")
    public abstract int countNotifications(String usn);
}
