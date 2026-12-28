package com.mitt.attendance.data.local;

import androidx.annotation.NonNull;
import androidx.room.Entity;

/** Synchronized per-subject attendance metrics and predictions, isolated by ownerUsn. */
@Entity(tableName = "subject_attendance", primaryKeys = {"ownerUsn", "subjectId"})
public class SubjectAttendanceEntity {

    @NonNull
    public String ownerUsn = "";

    public int subjectId;
    public String code;
    public String name;
    public String facultyName;
    public int plannedSessions;
    public int present;
    public int absent;
    public int excused;
    public int held;
    public int attended;
    public int remainingSessions;
    public int consecutiveAbsences;

    public Double percent;
    public Double projectedPercent;
    public Double maxPossiblePercent;
    public Double shortageProbability;
    public Double mlPredictedPercent;

    public Integer classesNeeded;
    public Integer canMiss;
    public String riskLevel;
}
