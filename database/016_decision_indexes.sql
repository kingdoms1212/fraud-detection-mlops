-- 대시보드(판정 시각)와 알림·오판 목록(대응 상태) 조회용. 거래 20만 건 측정값은 database/README.md
USE fraudops;

CREATE INDEX idx_decision_decided_at ON decisions (decided_at);
CREATE INDEX idx_decision_status ON decisions (response_status, prediction_id);
