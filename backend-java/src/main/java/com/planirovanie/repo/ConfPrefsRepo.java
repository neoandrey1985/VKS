package com.planirovanie.repo;

import com.planirovanie.entity.ConfPrefs;
import org.springframework.data.jpa.repository.JpaRepository;

public interface ConfPrefsRepo extends JpaRepository<ConfPrefs, Integer> {
}
