"""Run in the Studio process only; no distributed execution guarantee."""
import time,threading,os
def start(studio):
    if os.getenv("STUDIO_AUTO_WORKER")!="1": return
    if os.getenv("STUDIO_AUTH_MODE")=="oidc": raise RuntimeError("Automatic worker is local-mode only")
    def loop():
        while True:
            try:
                with studio.db() as c:
                    ids=[r["id"] for r in c.execute("SELECT id FROM runs")]
                for id in ids:
                    with studio.LOCK:
                        s=studio.load(id)
                        if s["status"] in ("ready","failed"):
                            studio.advance(id)
            except Exception:
                import logging
                logging.exception("Studio worker iteration failed")
            time.sleep(5)
    threading.Thread(target=loop,daemon=True,name="studio-worker").start()
