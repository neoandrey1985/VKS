package com.planirovanie.entity;

import com.fasterxml.jackson.annotation.JsonIgnore;
import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.persistence.*;

/** Sprint Review verdict: one decision per sprint and the accepted task ids. */
@Entity
@Table(name = "sprint_reviews")
@JsonIgnoreProperties(ignoreUnknown = true)
public class SprintReview {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY) @JsonIgnore public Long pk;
    @Column(name = "rv_id") @JsonProperty("id") public String rvId;
    public Integer sprint;
    public String verdict;
    public String accepted;
    public String note;
    @JsonIgnore public Integer ord;
}
