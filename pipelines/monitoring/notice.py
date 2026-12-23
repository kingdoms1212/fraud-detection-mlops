"""드리프트가 조치 기준을 넘으면 관리자에게 알린다. 재학습은 관리자가 화면에서 확인하고 요청한다."""

import logging
import os

from pipelines.retraining.failures import mail_sender

LOGGER = logging.getLogger(__name__)


def action_fields(report):
    return [item for item in report['distribution'] if item.get('level') == 'action']


def notify_action_needed(report, run_id):
    fields = action_fields(report)
    if not fields:
        return {'sent': False, 'reason': 'within_action_threshold'}
    recipient, send_mail = os.getenv('FRAUDOPS_ALERT_EMAIL_TO'), mail_sender()
    if not recipient or send_mail is None:
        LOGGER.warning('drift_notice_not_sent run_id=%s', run_id)
        return {'sent': False, 'reason': 'mail_not_configured'}
    lines = [f'- {item["field"]}: PSI {item["value"]}' for item in fields]
    try:
        send_mail(to=recipient, subject=f'[fraud-detection-mlops] 모델 {report["model_version"]} 분포 변화 확인 필요', body='\n'.join([
            f'최근 거래 분포가 기준 기간과 달라졌습니다. 조치 기준 PSI {report["psi_policy"]["action"]}', *lines, '',
            '관리자 화면의 드리프트 메뉴에서 확인한 뒤 재학습을 요청할 수 있습니다. 자동으로 재학습하지 않습니다.',
            f'Run ID: {run_id}']))
    except Exception as error:  # 알림 실패가 측정 결과를 실패로 만들지 않는다
        LOGGER.error('drift_notice_failed run_id=%s error_type=%s', run_id, type(error).__name__)
        return {'sent': False, 'reason': 'mail_failed'}
    return {'sent': True, 'fields': [item['field'] for item in fields]}
