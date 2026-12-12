package com.planirovanie.entity;

import com.fasterxml.jackson.annotation.JsonIgnore;
import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

/** User-created conference room of one team. The id is `c` plus letters and digits. */
@Entity
@Table(name = "conf_rooms")
@JsonIgnoreProperties(ignoreUnknown = true)
public class ConfRoom {
    @Id public String id;
    public String title;
    public String mode;
    public String host;
    public Integer sprint;
    @Column(name = "allow_rec") public Boolean allowRec;
    @Column(name = "rec_share") public Boolean recShare;
    @Column(name = "wait_host") public Boolean waitHost;
    public Long exp;
    @Column(length = 16000) public String rec;
    @Column(length = 16000) public String extra;
    @JsonIgnore public Integer ord;
}
