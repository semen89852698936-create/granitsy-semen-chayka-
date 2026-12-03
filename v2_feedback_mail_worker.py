"""Run in a separate persistent service; no browser polling or request sleeps."""
import logging
import time
import v2_feedback_routes as feedback
import paid_access as paid


def main():
    if not feedback.review_mail_ready() or feedback.settings() is None:
        raise RuntimeError("Review delivery not configured")
    while True:
        try:
            cfg = feedback.settings()
            if cfg is None or not feedback.review_mail_ready():
                raise RuntimeError("Review delivery disabled")
            db = feedback.store(cfg)
            ts = feedback.now()
            db.purge(ts)
            result = db.deliver_due(ts, paid.send_email)
            if result["sent"] or result["failed"]:
                logging.info("Review mail: sent=%s failed=%s", result["sent"], result["failed"])
        except Exception:
            logging.warning("Review mail worker unavailable")
        time.sleep(10)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
