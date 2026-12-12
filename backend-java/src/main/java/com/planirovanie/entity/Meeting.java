package com.planirovanie.entity;

import com.fasterxml.jackson.annotation.JsonIgnore;
import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

/** Ritual room of one team: provider, standing link, host and per-sprint recording links. */
@Entity
@Table(name = "meetings")
@JsonIgnoreProperties(ignoreUnknown = true)
public class Meeting {
    @Id @GeneratedValue(strategy = GenerationType.IDENTITY) @JsonIgnore public Long pk;
    public String ritual;
    public String provider;
    @Column(length = 2000) public String url;
    public String host;
    @Column(name = "rec", length = 16000) public String rec;
    @Column(name = "allow_rec") public Boolean allowRec;
    @Column(name = "rec_share") public Boolean recShare;
    @Column(name = "wait_host") public Boolean waitHost;
    /** Agenda, password, webinar, schedule, chat and protocol — not the standing columns. */
    @Column(length = 16000) public String extra;
    @JsonIgnore public Integer ord;
}
