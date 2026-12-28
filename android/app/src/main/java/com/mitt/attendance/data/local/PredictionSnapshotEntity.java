package com.mitt.attendance.data.local;

import androidx.annotation.NonNull;
import androidx.room.Entity;
import androidx.room.PrimaryKey;

/** Latest ML & baseline predictive analytics snapshot synchronized from the backend. */
@Entity(tableName = "prediction_snapshot")
public class PredictionSnapshotEntity {

    @PrimaryKey
    @NonNull
    public String ownerUsn = "";

    public long generatedAt;
    public double threshold;
    public Double currentPercent;
    public Double maxPossiblePercent;
    public Double projectedPercent;
    public Double mlPredictedPercent;
    public Double shortageProbability;
    public String riskLevel;
    public Integer classesNeeded;
    public Integer canMiss;
    public boolean modelAvailable;
    public String modelChosenName;
    public boolean modelSynthetic;
    public String subjectsJson;
    public String patternsJson;
}
