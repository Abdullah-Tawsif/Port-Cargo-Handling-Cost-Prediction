import re
import unittest

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
from database import Base
from models import Estimate, User, UserRole


class EstimateWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        cls.session_factory = sessionmaker(bind=cls.engine)
        Base.metadata.create_all(bind=cls.engine)

        with cls.session_factory() as db:
            cls.officer = User(
                full_name="Test Officer",
                username="test.officer",
                email="officer@example.test",
                employee_id="TEST-100",
                hashed_password=main._hash_password("test-officer-password"),
                role=UserRole.OFFICER,
            )
            cls.coo = User(
                full_name="Test COO",
                username="test.coo",
                email="coo@example.test",
                employee_id="TEST-COO",
                hashed_password=main._hash_password("test-coo-password"),
                role=UserRole.COO,
            )
            db.add_all([cls.officer, cls.coo])
            db.commit()
            cls.officer_id = cls.officer.id
            cls.coo_id = cls.coo.id

        def override_get_db():
            with cls.session_factory() as db:
                yield db

        main.app.dependency_overrides[main.get_db] = override_get_db
        cls.client = TestClient(main.app, follow_redirects=False)

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        main.app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=cls.engine)
        cls.engine.dispose()

    def _csrf(self, response):
        match = re.search(
            r'name="csrf_token" value="([^"]+)"', response.text
        )
        self.assertIsNotNone(match)
        return match.group(1)

    def _login(self, username, email, employee_id, password, role):
        login_page = self.client.get("/login")
        response = self.client.post(
            "/login",
            data={
                "csrf_token": self._csrf(login_page),
                "username": username,
                "email": email,
                "employee_id": employee_id,
                "password": password,
                "role": role.value,
            },
        )
        self.assertEqual(response.status_code, 303)

    def _logout(self, page="/dashboard"):
        response = self.client.post(
            "/logout", data={"csrf_token": self._csrf(self.client.get(page))}
        )
        self.assertEqual(response.status_code, 303)

    def test_submit_review_correct_and_approve_estimate(self):
        self._login(
            "test.officer",
            "officer@example.test",
            "TEST-100",
            "test-officer-password",
            UserRole.OFFICER,
        )
        cargo_fields = {
            "cargo_type": "Bagged cargo",
            "cargo_subtype": "Standard commodity bags",
            "cargo_quantity": "240",
            "quantity_unit": "bags",
            "operation_type": "Loading",
            "handling_method": "Mechanical",
            "handling_arrangement": "Ship to truck",
            "working_hours": "8",
            "general_labourers": "10",
            "crane_operators": "0",
            "payloader_operators": "0",
            "forklift_operators": "0",
            "reach_stacker_operators": "0",
            "prime_mover_operators": "0",
            "crane_count": "0",
            "crane_operating_hours": "0",
            "payloader_count": "0",
            "payloader_operating_hours": "0",
            "prime_mover_count": "0",
            "prime_mover_operating_hours": "0",
            "trailer_count": "0",
            "trailer_operating_hours": "0",
            "grab_quantity": "0",
            "other_lifting_gear_quantity": "0",
            "reefer_power_consumption_kwh": "0",
            "diesel_consumption_litres": "20",
        }
        prediction_page = self.client.get("/predict-cost")
        submit_response = self.client.post(
            "/predict-cost",
            data={**cargo_fields, "csrf_token": self._csrf(prediction_page)},
        )
        self.assertEqual(submit_response.status_code, 303)
        estimate_id = submit_response.headers["location"].rsplit("/", 1)[-1]

        with self.session_factory() as db:
            estimate = db.query(Estimate).filter_by(estimate_id=estimate_id).one()
            self.assertEqual(estimate.status, "Pending Review")
            self.assertEqual(estimate.submitted_by_id, self.officer_id)
            self.assertGreater(estimate.predicted_cost, 0)

        dashboard_response = self.client.get("/dashboard")
        self.assertIn(estimate_id, dashboard_response.text)
        history_response = self.client.get("/estimates")
        self.assertIn(estimate_id, history_response.text)
        pdf_response = self.client.get(f"/estimates/{estimate_id}/report.pdf")
        self.assertEqual(pdf_response.status_code, 200)
        self.assertTrue(pdf_response.content.startswith(b"%PDF-"))

        self._logout("/dashboard")
        self._login(
            "test.coo",
            "coo@example.test",
            "TEST-COO",
            "test-coo-password",
            UserRole.COO,
        )
        admin_dashboard_response = self.client.get("/admin")
        self.assertIn("Monthly estimates", admin_dashboard_response.text)
        self.assertIn("CARGO MIX", admin_dashboard_response.text)
        admin_history_response = self.client.get("/admin/estimates")
        self.assertIn(estimate_id, admin_history_response.text)
        user_management_response = self.client.get("/admin/users")
        self.assertIn("Employee directory", user_management_response.text)
        review_page = self.client.get(f"/admin/estimates/{estimate_id}")
        review_response = self.client.post(
            f"/admin/estimates/{estimate_id}/review",
            data={
                "csrf_token": self._csrf(review_page),
                "status": "Corrections Requested",
                "review_note": "Please verify the labour count.",
            },
        )
        self.assertEqual(review_response.status_code, 303)

        self._logout("/admin")
        self._login(
            "test.officer",
            "officer@example.test",
            "TEST-100",
            "test-officer-password",
            UserRole.OFFICER,
        )
        correction_page = self.client.get(f"/predict-cost?estimate_id={estimate_id}")
        self.assertIn("Corrections requested", correction_page.text)
        cargo_fields["general_labourers"] = "11"
        resubmit_response = self.client.post(
            "/predict-cost",
            data={
                **cargo_fields,
                "estimate_id": estimate_id,
                "csrf_token": self._csrf(correction_page),
            },
        )
        self.assertEqual(resubmit_response.status_code, 303)
        with self.session_factory() as db:
            estimate = db.query(Estimate).filter_by(estimate_id=estimate_id).one()
            self.assertEqual(estimate.status, "Pending Review")
            self.assertEqual(estimate.details["general_labourers"], 11.0)

        self._logout("/dashboard")
        self._login(
            "test.coo",
            "coo@example.test",
            "TEST-COO",
            "test-coo-password",
            UserRole.COO,
        )
        review_page = self.client.get(f"/admin/estimates/{estimate_id}")
        approval_response = self.client.post(
            f"/admin/estimates/{estimate_id}/review",
            data={
                "csrf_token": self._csrf(review_page),
                "status": "Approved",
                "review_note": "",
            },
        )
        self.assertEqual(approval_response.status_code, 303)
        with self.session_factory() as db:
            estimate = db.query(Estimate).filter_by(estimate_id=estimate_id).one()
            self.assertEqual(estimate.status, "Approved")
            self.assertEqual(estimate.reviewed_by_id, self.coo_id)

        rejection_id = "EST-TEST-REJECT"
        with self.session_factory() as db:
            db.add(
                Estimate(
                    estimate_id=rejection_id,
                    submitted_by_id=self.officer_id,
                    cargo_type="Dry bulk",
                    cargo_quantity=100,
                    quantity_unit="MT",
                    details={"cargo_type": "Dry bulk"},
                    predicted_cost=2000,
                    status="Pending Review",
                )
            )
            db.commit()
        rejection_page = self.client.get(f"/admin/estimates/{rejection_id}")
        missing_note = self.client.post(
            f"/admin/estimates/{rejection_id}/review",
            data={
                "csrf_token": self._csrf(rejection_page),
                "status": "Rejected",
                "review_note": "",
            },
        )
        self.assertEqual(missing_note.status_code, 200)
        self.assertIn("Add a note when rejecting", missing_note.text)
        rejection_page = self.client.get(f"/admin/estimates/{rejection_id}")
        rejected = self.client.post(
            f"/admin/estimates/{rejection_id}/review",
            data={
                "csrf_token": self._csrf(rejection_page),
                "status": "Rejected",
                "review_note": "Supporting cargo details are incomplete.",
            },
        )
        self.assertEqual(rejected.status_code, 303)
        with self.session_factory() as db:
            estimate = db.query(Estimate).filter_by(estimate_id=rejection_id).one()
            self.assertEqual(estimate.status, "Rejected")


if __name__ == "__main__":
    unittest.main()
