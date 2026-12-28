package com.mitt.attendance.data.local;

import androidx.annotation.NonNull;
import androidx.room.Entity;
import androidx.room.Index;

/**
 * Class-by-class attendance records synchronized from the backend so history and records
 * can be filtered by subject, date, and status completely offline.
 */
@Entity(
        tableName = "attendance_history",
        primaryKeys = {"ownerUsn", "attendanceId"},
        indices = {
                @Index({"ownerUsn", "sessionDate"}),
                @Index({"ownerUsn", "subjectCode"})
        }
)
public class AttendanceHistoryEntity {

    @NonNull
    public String ownerUsn = "";

    public int attendanceId;
    public int sessionId;
    public String sessionDate; // ISO yyyy-MM-dd
    public String startTime;   // HH:mm or HH:mm:ss
    public String sessionStatus;
    public String subjectCode;
    public String subjectName;
    public String facultyName;
    public String sessionTopic;
    public String status;      // present | absent | excused
    public String method;
    public Double confidence;
    public String absenceRequestStatus;
    public String weekday;     // Monday..Sunday (optional)
}
