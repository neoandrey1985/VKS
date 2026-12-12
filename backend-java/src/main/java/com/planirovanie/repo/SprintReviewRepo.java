package com.planirovanie.repo;

import com.planirovanie.entity.SprintReview;
import org.springframework.data.jpa.repository.JpaRepository;
import java.util.List;

public interface SprintReviewRepo extends JpaRepository<SprintReview, Long> {
    List<SprintReview> findAllByOrderByOrdAsc();
}
