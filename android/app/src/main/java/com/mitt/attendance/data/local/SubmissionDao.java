package com.mitt.attendance.data.local;

import androidx.room.Dao;
import androidx.room.Insert;
import androidx.room.OnConflictStrategy;
import androidx.room.Query;
import androidx.room.Transaction;

import java.util.List;

@Dao
public abstract class SubmissionDao {

    // ---------------------------------------------------------------- Absence Requests
    @Query("SELECT * FROM absence_requests WHERE ownerUsn = :usn ORDER BY "
            + "CASE WHEN syncState = 'PENDING_UPLOAD' THEN 0 WHEN syncState = 'FAILED' THEN 1 ELSE 2 END, "
            + "createdAt DESC, localId DESC")
    public abstract List<AbsenceRequestEntity> getAbsenceRequests(String usn);

    @Query("SELECT * FROM absence_requests WHERE ownerUsn = :usn AND syncState = 'PENDING_UPLOAD' ORDER BY createdAt ASC")
    public abstract List<AbsenceRequestEntity> getPendingAbsenceRequests(String usn);

    @Query("SELECT COUNT(*) FROM absence_requests WHERE ownerUsn = :usn AND (syncState = 'PENDING_UPLOAD' OR status = 'pending')")
    public abstract int countOpenAbsenceRequests(String usn);

    @Query("SELECT COUNT(*) FROM absence_requests WHERE ownerUsn = :usn AND attendanceId = :attendanceId "
            + "AND (syncState = 'PENDING_UPLOAD' OR status IN ('pending', 'approved'))")
    public abstract int hasOpenAbsenceForAttendance(String usn, int attendanceId);

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    public abstract void upsertAbsenceRequest(AbsenceRequestEntity item);

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    public abstract void upsertAbsenceRequests(List<AbsenceRequestEntity> items);

    @Query("DELETE FROM absence_requests WHERE ownerUsn = :usn AND syncState = 'SYNCED'")
    public abstract void deleteSyncedAbsenceRequests(String usn);

    @Query("DELETE FROM absence_requests WHERE localId = :localId")
    public abstract void deleteAbsenceRequestById(String localId);

    @Query("DELETE FROM absence_requests WHERE ownerUsn = :usn")
    public abstract void deleteAllAbsenceRequestsForUser(String usn);

    @Transaction
    public void replaceSyncedAbsenceRequests(String usn, List<AbsenceRequestEntity> synced) {
        deleteSyncedAbsenceRequests(usn);
        if (synced != null && !synced.isEmpty()) {
            upsertAbsenceRequests(synced);
        }
    }

    // ---------------------------------------------------------------- Leave Certificates
    @Query("SELECT * FROM leave_requests WHERE ownerUsn = :usn ORDER BY "
            + "CASE WHEN syncState = 'PENDING_UPLOAD' THEN 0 WHEN syncState = 'FAILED' THEN 1 ELSE 2 END, "
            + "createdAt DESC, localId DESC")
    public abstract List<LeaveRequestEntity> getLeaveRequests(String usn);

    @Query("SELECT * FROM leave_requests WHERE ownerUsn = :usn AND syncState = 'PENDING_UPLOAD' ORDER BY createdAt ASC")
    public abstract List<LeaveRequestEntity> getPendingLeaveRequests(String usn);

    @Query("SELECT COUNT(*) FROM leave_requests WHERE ownerUsn = :usn AND syncState = 'PENDING_UPLOAD'")
    public abstract int countPendingLeaveUploads(String usn);

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    public abstract void upsertLeaveRequest(LeaveRequestEntity item);

    @Insert(onConflict = OnConflictStrategy.REPLACE)
    public abstract void upsertLeaveRequests(List<LeaveRequestEntity> items);

    @Query("DELETE FROM leave_requests WHERE ownerUsn = :usn AND syncState = 'SYNCED'")
    public abstract void deleteSyncedLeaveRequests(String usn);

    @Query("DELETE FROM leave_requests WHERE localId = :localId")
    public abstract void deleteLeaveRequestById(String localId);

    @Query("DELETE FROM leave_requests WHERE ownerUsn = :usn")
    public abstract void deleteAllLeaveRequestsForUser(String usn);

    @Transaction
    public void replaceSyncedLeaveRequests(String usn, List<LeaveRequestEntity> synced) {
        deleteSyncedLeaveRequests(usn);
        if (synced != null && !synced.isEmpty()) {
            upsertLeaveRequests(synced);
        }
    }
}
