package com.planirovanie.repo;

import com.planirovanie.entity.ConfRoom;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface ConfRoomRepo extends JpaRepository<ConfRoom, String> {
    List<ConfRoom> findAllByOrderByOrdAsc();
}
