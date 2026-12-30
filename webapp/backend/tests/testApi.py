"""
End-to-end API tests: submit -> duplicate check -> PHI decision -> status update (roadmap weeks 15-16).
Uses a SEPARATE database <DB_NAME>_test (created and emptied by the test), never your real data.
Run from webapp\\backend:   python -m unittest discover -s tests -v
"""
import os
import unittest

os.environ["DB_NAME"] = os.environ.get("DB_NAME_TEST") or (os.environ.get("DB_NAME", "denguefusion") + "_test")
os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 32)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app import initDb  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Report, Review, User  # noqa: E402
from app.security import hashPassword  # noqa: E402

BASE = (6.857905, 79.866284)   # Dehiwala, behind the school (dummy site)


def offset(dNorthM, dEastM):
    return BASE[0] + dNorthM / 111320.0, BASE[1] + dEastM / 110500.0


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        initDb.createDatabase()
        initDb.enablePostgis()
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        with SessionLocal() as db:
            db.add(User(username="phi1", role="phi", passwordHash=hashPassword("phipass1")))
            db.add(User(username="admin", role="admin", passwordHash=hashPassword("adminpass")))
            db.commit()
        cls.c = TestClient(app)
        cls.c.__enter__()
        tok = cls.c.post("/api/auth/login", json={"username": "phi1", "password": "phipass1"}).json()["token"]
        cls.phi = {"Authorization": f"Bearer {tok}"}

    @classmethod
    def tearDownClass(cls):
        cls.c.__exit__(None, None, None)

    def submit(self, text, dn=0, de=0, acc=10, **kw):
        lat, lon = offset(dn, de)
        r = self.c.post("/api/reports", json=dict(description=text, lat=lat, lon=lon, accuracyM=acc, **kw))
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def row(self, code):
        with SessionLocal() as db:
            return db.scalar(select(Report).where(Report.trackingCode == code))

    def test1FullPath(self):
        a = self.submit("පාසල පිටුපස පොල් ලෙලි වල වතුර රැඳිලා", category="container", siteType="school", area="Dehiwala")
        self.assertFalse(a["linkedToExisting"])
        b = self.submit("Coconut shells with rain water behind the school", dn=4, de=3,
                        category="container", siteType="school", area="Dehiwala")
        rb = self.row(b["trackingCode"])
        self.assertEqual(rb.decision, "Duplicate", rb.decisionReason)
        self.assertEqual(rb.incidentId, self.row(a["trackingCode"]).incidentId)
        self.assertLess(rb.engineMs, 2000)                       # NFR-01
        ex = rb.explanation
        self.assertEqual(set(ex["features"]), {"T", "G", "M", "C"})
        self.assertAlmostEqual(ex["S"], rb.score, places=3)
        # far away -> own incident
        far = self.submit("old tyres with water near the temple", dn=900, de=0)
        self.assertEqual(self.row(far["trackingCode"]).decision, "Non-Duplicate")
        # citizen status page
        t = self.c.get(f"/api/reports/track/{b['trackingCode']}").json()
        self.assertEqual(t["status"], "Submitted")
        self.assertEqual(t["reportsAtSameSite"], 2)
        # PHI closes the incident as cleared -> a later report there is a recurrence (status gate)
        incId = rb.incidentId
        r = self.c.post(f"/api/phi/incidents/{incId}/status", json={"status": "Cleared", "note": "inspected"},
                        headers=self.phi)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.c.get(f"/api/reports/track/{b['trackingCode']}").json()["status"], "Cleared")
        again = self.submit("Coconut shells with water behind the school again", dn=2, de=1,
                            category="container", siteType="school", area="Dehiwala")
        ra = self.row(again["trackingCode"])
        self.assertNotEqual(ra.incidentId, incId)
        self.assertIn("status", ra.explanation["triggered"])

    def test2DeferredReview(self):
        # same text, second point d metres away: some d lands in the review band -> a PHI review
        made = first = None
        for i, d in enumerate((30, 40, 45, 50, 55, 60, 70, 80)):
            lat, lon = offset(5000 + 2000 * i, 0)
            first = self.c.post("/api/reports", json=dict(description="garbage pile with water near the market",
                                                          lat=lat, lon=lon, accuracyM=5)).json()
            x = self.c.post("/api/reports", json=dict(description="water collecting in garbage near the market",
                                                      lat=lat + d / 111320.0, lon=lon, accuracyM=5)).json()
            if x["underReview"]:
                made = x
                break
        self.assertIsNotNone(made, "no distance gave a deferral")
        q = self.c.get("/api/phi/queue", headers=self.phi).json()
        self.assertTrue(q)
        rv = q[0]
        det = self.c.get(f"/api/phi/reviews/{rv['id']}", headers=self.phi).json()
        self.assertIn("features", det["report"]["explanation"])
        self.assertIsNotNone(det["distanceM"])
        r = self.c.post(f"/api/phi/reviews/{rv['id']}/confirm", json={"note": "same pile"}, headers=self.phi)
        self.assertEqual(r.status_code, 200, r.text)
        with SessionLocal() as db:
            v = db.get(Review, rv["id"])
            rep = db.get(Report, v.reportId)
            self.assertEqual(v.state, "confirmed")
            self.assertEqual(rep.incidentId, v.candidateIncidentId)
        self.assertEqual(self.c.post(f"/api/phi/reviews/{rv['id']}/reject", json={}, headers=self.phi).status_code, 409)
        log = self.c.get("/api/phi/log", headers=self.phi).json()
        self.assertTrue(any(a["action"] == "confirm duplicate" for a in log))   # NFR-06
        self.assertTrue(first["trackingCode"].startswith("DF-"))

    def test3MapStatsAuth(self):
        self.assertEqual(self.c.get("/api/phi/queue").status_code, 401)
        m = self.c.get("/api/map/incidents", params={"bbox": "79.8,6.8,80.0,7.0"}, headers=self.phi)
        self.assertEqual(m.status_code, 200, m.text)
        self.assertTrue(all(6.8 <= i["lat"] <= 7.0 for i in m.json()))
        s = self.c.get("/api/phi/stats", headers=self.phi).json()
        self.assertGreater(s["reports"], 0)
        self.assertEqual(s["engine"]["method"], "P")
        reg = self.c.post("/api/auth/register", json={"username": "citizen1", "password": "secret12"}).json()
        h = {"Authorization": f"Bearer {reg['token']}"}
        self.assertEqual(self.c.get("/api/phi/queue", headers=h).status_code, 403)
        lat, lon = offset(-3000, 0)
        self.c.post("/api/reports", json=dict(description="flower pot trays with water", lat=lat, lon=lon), headers=h)
        self.assertEqual(len(self.c.get("/api/my/reports", headers=h).json()), 1)
        self.assertEqual(self.c.post("/api/reports", json=dict(description="x tyres", lat=lat, lon=lon,
                                                               category="nope")).status_code, 422)


if __name__ == "__main__":
    unittest.main()
