package com.planirovanie.repo;

import com.planirovanie.entity.Meeting;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.List;

public interface MeetingRepo extends JpaRepository<Meeting, Long> {
    List<Meeting> findAllByOrderByOrdAsc();
}
