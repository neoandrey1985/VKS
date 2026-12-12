package com.planirovanie.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

/** Entry preferences for in-app rooms of one team (microphone, camera, background). */
@Entity
@Table(name = "conf_prefs")
public class ConfPrefs {
    @Id public Integer id;
    @Column(length = 4000) public String data;
}
