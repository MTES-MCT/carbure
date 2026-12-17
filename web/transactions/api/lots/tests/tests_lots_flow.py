from datetime import date

from django.contrib.auth import get_user_model
from django.db.models import Count
from django.test import TestCase
from django.urls import reverse
from django_otp.plugins.otp_email.models import EmailDevice

from certificates.models import DoubleCountingRegistration
from core.carburetypes import CarbureCertificatesErrors, CarbureError, CarbureSanityCheckErrors
from core.models import CarbureLot, CarbureLotEvent, CarbureStock, Entity, GenericError, MatierePremiere, UserRights
from doublecount.models import DoubleCountingApplication, DoubleCountingProduction
from transactions.api.lots.tests.tests_utils import get_lot
from transactions.factories.certificate import GenericCertificateFactory
from transactions.models import Depot, ProductionSite, YearConfig


class LotsFlowTest(TestCase):
    fixtures = [
        "json/biofuels.json",
        "json/feedstock.json",
        "json/countries.json",
        "json/depots.json",
        "json/entities.json",
        "json/entities_sites.json",
    ]

    def setUp(self):
        user_model = get_user_model()
        # let's create a user
        self.password = "totopouet"
        self.user1 = user_model.objects.create_user(
            email="testuser1@toto.com",
            name="Le Super Testeur 1",
            password=self.password,
        )
        loggedin = self.client.login(username=self.user1.email, password=self.password)
        assert loggedin
        self.producer = (
            Entity.objects.filter(entity_type=Entity.PRODUCER)
            .annotate(psites=Count("entitysite__site"))
            .filter(psites__gt=0)[0]
        )
        self.trader = Entity.objects.filter(entity_type=Entity.TRADER)[0]
        self.trader.default_certificate = "TRADER_CERTIFICATE"
        self.trader.save()
        self.operator = Entity.objects.filter(entity_type=Entity.OPERATOR)[0]
        UserRights.objects.update_or_create(entity=self.producer, user=self.user1, role=UserRights.RW)
        UserRights.objects.update_or_create(entity=self.trader, user=self.user1, role=UserRights.RW)
        UserRights.objects.update_or_create(entity=self.operator, user=self.user1, role=UserRights.RW)

        GenericCertificateFactory.create(
            certificate_id="VALID",
            valid_from=date(2000, 1, 1),
            valid_until=date(3000, 1, 1),
        )

        # pass otp verification
        response = self.client.get(reverse("auth-request-otp"))
        assert response.status_code == 200
        device, created = EmailDevice.objects.get_or_create(user=self.user1)
        response = self.client.post(reverse("auth-verify-otp"), {"otp_token": device.token})
        assert response.status_code == 200

    def create_draft_v2(self, **kwargs):
        lot = get_lot(self.producer)
        lot.update(kwargs)
        return self.client.post(reverse("transactions-lots-add"), lot)

    def create_draft(self, lot=None, **kwargs):
        if lot is None:
            lot = get_lot(self.producer)
        lot["supplier_certificate"] = "VALID"
        lot.update(kwargs)
        response = self.client.post(reverse("transactions-lots-add"), lot)
        assert response.status_code == 200
        data = response.json()["data"]
        lot_id = data["id"]
        lot = CarbureLot.objects.get(id=lot_id)
        return lot

    def send_lot(self, lot):
        response = self.client.post(
            reverse("transactions-lots-send"),
            {"entity_id": self.producer.id, "selection": [lot.id]},
        )
        assert response.status_code == 200
        lot = CarbureLot.objects.get(id=lot.id)
        return lot

    def test_create_draft(self, **kwargs):
        YearConfig.objects.create(year=2018, locked=True)  # 2021 is the right year
        lot = self.create_draft(**kwargs)
        assert lot.lot_status == CarbureLot.DRAFT

    def test_create_draft_on_locked_year(self, **kwargs):
        YearConfig.objects.create(year=2021, locked=True)
        lot = get_lot(self.producer)
        lot.update(kwargs)
        response = self.client.post(reverse("transactions-lots-add"), lot)
        assert response.status_code == 200
        lot_id = response.json()["data"]["id"]

        response = self.client.get(
            reverse("transactions-lots-details"),
            {"lot_id": lot_id, "entity_id": self.producer.id},
        )
        errors = response.json()["data"]["errors"]
        assert errors[0]["error"] == CarbureError.YEAR_LOCKED

    def test_update_lot(self):
        YearConfig.objects.create(year=2018, locked=True)
        lotdata = get_lot(entity=self.producer)
        lot = self.create_draft(lot=lotdata)
        lotdata["lot_id"] = lot.id
        lotdata["volume"] = 42000
        lotdata["delivery_date"] = "01/01/2022"
        response = self.client.post(reverse("transactions-lots-update"), lotdata)
        assert response.status_code == 200
        lot = CarbureLot.objects.get(id=lot.id)
        assert lot.volume == 42000
        assert lot.year == 2022

    def test_delete_lot(self):
        lot = self.create_draft()
        response = self.client.post(
            reverse("transactions-lots-delete"),
            {"entity_id": self.producer.id, "selection": [lot.id]},
        )
        assert response.status_code == 200
        assert not CarbureLot.objects.filter(id=lot.id).exists()

        lot = self.send_lot(self.create_draft())
        response = self.client.post(
            reverse("transactions-lots-delete"),
            {"entity_id": self.producer.id, "selection": [lot.id]},
        )  # cannot delete a lot not in draft
        assert response.status_code == 200
        lot.refresh_from_db()
        assert lot.lot_status == CarbureLot.DELETED

        lot = self.create_draft()
        response = self.client.post(
            reverse("transactions-lots-delete"),
            {"entity_id": self.trader.id, "selection": [lot.id]},
        )  # cannot delete someone else's lot
        assert response.status_code == 400

    def test_duplicate_lot(self):
        lot = self.create_draft()
        response = self.client.post(
            reverse("transactions-lots-duplicate"),
            {"entity_id": self.producer.id, "lot_id": lot.id},
        )
        assert response.status_code == 200
        response = self.client.post(
            reverse("transactions-lots-duplicate"),
            {"entity_id": self.trader.id, "lot_id": lot.id},
        )
        assert response.status_code == 403

    def test_send(self):
        lot = self.create_draft()
        lot = self.send_lot(lot)
        assert lot.lot_status == CarbureLot.PENDING

    def test_draft_with_unauthorized_double_counting_quota_cannot_be_sent(self):
        """A draft is saved with the quota error and can be sent after quota approval."""
        feedstock = MatierePremiere.biofuel.get(code="BETTERAVE")
        feedstock.is_double_compte = True
        feedstock.save()
        lot_data = get_lot(self.producer)
        site = ProductionSite.objects.get(name=lot_data["carbure_production_site"])
        application = DoubleCountingApplication.objects.create(
            production_site=site,
            producer=self.producer,
            certificate_id="FR_TEST_2021",
            period_start=date(2021, 1, 1),
            period_end=date(2021, 12, 31),
        )
        DoubleCountingRegistration.objects.create(
            certificate_id=application.certificate_id,
            production_site=site,
            application=application,
            valid_from=date(2021, 1, 1),
            valid_until=date(2021, 12, 31),
        )
        lot = self.create_draft(lot=lot_data)
        self.assertEqual(lot.lot_status, CarbureLot.DRAFT)
        self.assertTrue(
            GenericError.objects.filter(
                lot=lot, error=CarbureCertificatesErrors.DOUBLE_COUNTING_QUOTA_NOT_AUTHORIZED, is_blocking=True
            ).exists()
        )
        response = self.client.post(
            reverse("transactions-lots-send"), {"entity_id": self.producer.id, "selection": [lot.id]}
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["data"]["rejected"], 1)
        lot.refresh_from_db()
        self.assertEqual(lot.lot_status, CarbureLot.DRAFT)

        DoubleCountingProduction.objects.create(
            dca=application, year=2021, biofuel=lot.biofuel, feedstock=feedstock, approved_quota=1
        )
        self.assertEqual(self.send_lot(lot).lot_status, CarbureLot.PENDING)

    def test_accept_in_stock(self):
        lot = self.create_draft(carbure_client_id=self.trader.id)
        lot = self.send_lot(lot)

        response = self.client.post(
            reverse("transactions-lots-accept-in-stock"),
            {"entity_id": self.trader.id, "selection": [lot.id]},
        )
        assert response.status_code == 200
        lot = CarbureLot.objects.get(id=lot.id)
        assert lot.lot_status == CarbureLot.ACCEPTED
        assert lot.delivery_type == CarbureLot.STOCK
        stock = CarbureStock.objects.filter(parent_lot=lot).count()
        assert stock == 1

    def test_accept_rfc(self):
        """Accept a lot as RFC (Release for Consumption)."""
        lot = self.create_draft(carbure_client_id=self.operator.id)
        lot = self.send_lot(lot)
        assert lot.lot_status == CarbureLot.PENDING
        assert lot.delivery_type == CarbureLot.UNKNOWN
        response = self.client.post(
            reverse("transactions-lots-accept-release-for-consumption"),
            {
                "entity_id": self.operator.id,
                "selection": [lot.id],
                "usage": CarbureLot.USAGE_ROAD,
            },
        )
        assert response.status_code == 200
        lot = CarbureLot.objects.get(id=lot.id)
        assert lot.lot_status == CarbureLot.ACCEPTED
        assert lot.delivery_type == CarbureLot.RFC
        assert lot.usage == CarbureLot.USAGE_ROAD
        assert lot.usage_precision == ""

    def test_accept_rfc_requires_usage(self):
        """Usage is required to accept a lot as RFC."""
        lot = self.create_draft(carbure_client_id=self.operator.id)
        lot = self.send_lot(lot)

        response = self.client.post(
            reverse("transactions-lots-accept-release-for-consumption"),
            {"entity_id": self.operator.id, "selection": [lot.id]},
        )

        assert response.status_code == 400
        lot.refresh_from_db()
        assert lot.lot_status == CarbureLot.PENDING
        assert lot.delivery_type == CarbureLot.UNKNOWN

    def test_accept_rfc_requires_usage_precision_for_other(self):
        """Usage precision is required when usage is 'other'."""
        lot = self.create_draft(carbure_client_id=self.operator.id)
        lot = self.send_lot(lot)

        response = self.client.post(
            reverse("transactions-lots-accept-release-for-consumption"),
            {
                "entity_id": self.operator.id,
                "selection": [lot.id],
                "usage": CarbureLot.USAGE_OTHER,
            },
        )

        assert response.status_code == 400
        lot.refresh_from_db()
        assert lot.lot_status == CarbureLot.PENDING
        assert lot.delivery_type == CarbureLot.UNKNOWN

    def test_accept_rfc_stores_usage_precision_for_other(self):
        """Usage precision is stored when usage is 'other'."""
        lot = self.create_draft(carbure_client_id=self.operator.id)
        lot = self.send_lot(lot)

        response = self.client.post(
            reverse("transactions-lots-accept-release-for-consumption"),
            {
                "entity_id": self.operator.id,
                "selection": [lot.id],
                "usage": CarbureLot.USAGE_OTHER,
                "usage_precision": "Usage expérimental",
            },
        )

        assert response.status_code == 200
        lot.refresh_from_db()
        assert lot.lot_status == CarbureLot.ACCEPTED
        assert lot.delivery_type == CarbureLot.RFC
        assert lot.usage == CarbureLot.USAGE_OTHER
        assert lot.usage_precision == "Usage expérimental"

    def test_send_rfc(self):
        efpe = Depot.objects.filter(site_type=Depot.EFPE).first()
        assert efpe is not None

        lot = self.create_draft(
            unknown_client="CLIENT MAC",
            delivery_type="RFC",
            carbure_client_id="",
            carbure_delivery_site_depot_id=efpe.depot_id,
            usage=CarbureLot.USAGE_ROAD,
        )
        assert lot.usage == CarbureLot.USAGE_ROAD
        assert lot.usage_precision == ""
        lot = self.send_lot(lot)
        assert lot.lot_status == CarbureLot.ACCEPTED
        assert lot.delivery_type == CarbureLot.RFC

    def test_accept_trading_to_carbure_client(self):
        lot = self.create_draft(carbure_client_id=self.trader.id)
        lot = self.send_lot(lot)
        assert lot.lot_status == CarbureLot.PENDING
        assert lot.delivery_type == CarbureLot.UNKNOWN

        response = self.client.post(
            reverse("transactions-lots-accept-trading"),
            {
                "entity_id": self.trader.id,
                "selection": [lot.id],
                "client_entity_id": self.operator.id,
                "certificate": "VALID",
            },
        )
        assert response.status_code == 200
        lot = CarbureLot.objects.get(id=lot.id)
        assert lot.lot_status == CarbureLot.ACCEPTED
        assert lot.delivery_type == CarbureLot.TRADING
        child = CarbureLot.objects.get(parent_lot=lot)
        assert child.lot_status == CarbureLot.PENDING
        assert child.delivery_type == CarbureLot.UNKNOWN

    def test_accept_trading_with_invalid_certificate_rolls_back(self):
        lot = self.send_lot(self.create_draft(carbure_client_id=self.trader.id))
        lots_before = list(CarbureLot.objects.order_by("pk").values())
        events_before = list(CarbureLotEvent.objects.order_by("pk").values())
        errors_before = list(GenericError.objects.order_by("pk").values())

        response = self.client.post(
            reverse("transactions-lots-accept-trading"),
            {
                "entity_id": self.trader.id,
                "selection": [lot.id],
                "client_entity_id": self.operator.id,
                "certificate": "INVALID",
            },
        )

        assert response.status_code == 400
        data = response.json()
        assert data["status"] == "error"
        assert len(data["errors"]) == 1
        assert data["errors"][0]["error"] == CarbureSanityCheckErrors.INVALID_CERTIFICATE
        assert data["errors"][0]["lot_id"] == lot.id
        assert data["errors"][0]["field"] == "supplier_certificate"
        assert data["errors"][0]["is_blocking"] is True
        assert list(CarbureLot.objects.order_by("pk").values()) == lots_before
        assert list(CarbureLotEvent.objects.order_by("pk").values()) == events_before
        assert list(GenericError.objects.order_by("pk").values()) == errors_before

    def test_accept_trading_to_unknown_client_rolls_back(self):
        lot = self.create_draft(carbure_client_id=self.trader.id)
        lot = self.send_lot(lot)
        assert lot.lot_status == CarbureLot.PENDING
        assert lot.delivery_type == CarbureLot.UNKNOWN
        lots_before = list(CarbureLot.objects.order_by("pk").values())
        events_before = list(CarbureLotEvent.objects.order_by("pk").values())
        errors_before = list(GenericError.objects.order_by("pk").values())

        response = self.client.post(
            reverse("transactions-lots-accept-trading"),
            {
                "entity_id": self.trader.id,
                "selection": [lot.id],
                "unknown_client": "TRADER CLIENT",
                "certificate": "VALID",
            },
        )
        assert response.status_code == 400
        data = response.json()
        assert data["status"] == "error"
        assert {error["error"] for error in data["errors"]} == {
            CarbureSanityCheckErrors.MISSING_CARBURE_CLIENT,
            CarbureSanityCheckErrors.MISSING_DELIVERY_TYPE,
        }
        assert all(error["is_blocking"] for error in data["errors"])
        assert {error["lot_id"] for error in data["errors"]} == {lot.id}
        assert list(CarbureLot.objects.order_by("pk").values()) == lots_before
        assert list(CarbureLotEvent.objects.order_by("pk").values()) == events_before
        assert list(GenericError.objects.order_by("pk").values()) == errors_before

    def test_accept_processing(self):
        lot = self.create_draft(carbure_client_id=self.trader.id)
        lot = self.send_lot(lot)
        assert lot.lot_status == CarbureLot.PENDING
        assert lot.delivery_type == CarbureLot.UNKNOWN

        response = self.client.post(
            reverse("transactions-lots-accept-processing"),
            {
                "entity_id": self.trader.id,
                "selection": [lot.id],
                "processing_entity_id": self.operator.id,
            },
        )
        assert response.status_code == 200
        lot = CarbureLot.objects.get(id=lot.id)
        assert lot.lot_status == CarbureLot.ACCEPTED
        assert lot.delivery_type == CarbureLot.PROCESSING
        child = CarbureLot.objects.get(parent_lot=lot)
        assert child.lot_status == CarbureLot.PENDING
        assert child.delivery_type == CarbureLot.UNKNOWN

    def test_accept_processing_with_blocking_child_rolls_back_all_lots(self):
        valid_lot = self.send_lot(self.create_draft(carbure_client_id=self.trader.id))
        invalid_lot = self.send_lot(self.create_draft(carbure_client_id=self.trader.id))
        # Simulate a change that the background sanity checks have not picked up yet.
        CarbureLot.objects.filter(pk=invalid_lot.pk).update(supplier_certificate="")
        assert valid_lot.lot_status == invalid_lot.lot_status == CarbureLot.PENDING
        assert not GenericError.objects.filter(lot__in=[valid_lot, invalid_lot], is_blocking=True).exists()
        lots_before = list(CarbureLot.objects.order_by("pk").values())
        events_before = list(CarbureLotEvent.objects.order_by("pk").values())
        errors_before = list(GenericError.objects.order_by("pk").values())

        response = self.client.post(
            reverse("transactions-lots-accept-processing"),
            {
                "entity_id": self.trader.id,
                "selection": [valid_lot.id, invalid_lot.id],
                "processing_entity_id": self.operator.id,
            },
        )

        assert response.status_code == 400
        data = response.json()
        assert data["status"] == "error"
        assert len(data["errors"]) == 1
        assert data["errors"][0]["error"] == CarbureCertificatesErrors.MISSING_SUPPLIER_CERTIFICATE
        assert data["errors"][0]["lot_id"] == invalid_lot.id
        assert data["errors"][0]["field"] == "supplier_certificate"
        assert data["errors"][0]["is_blocking"] is True
        assert list(CarbureLot.objects.order_by("pk").values()) == lots_before
        assert list(CarbureLotEvent.objects.order_by("pk").values()) == events_before
        assert list(GenericError.objects.order_by("pk").values()) == errors_before

    def test_accept_trading_and_processing_allow_non_blocking_errors(self):
        for action, params in [
            ("trading", {"client_entity_id": self.operator.id, "certificate": "VALID"}),
            ("processing", {"processing_entity_id": self.operator.id}),
        ]:
            with self.subTest(action=action):
                lot = self.send_lot(self.create_draft(carbure_client_id=self.trader.id, el=-1))

                response = self.client.post(
                    reverse(f"transactions-lots-accept-{action}"),
                    {"entity_id": self.trader.id, "selection": [lot.id], **params},
                )

                assert response.status_code == 200
                lot.refresh_from_db()
                assert lot.lot_status == CarbureLot.ACCEPTED
                child = CarbureLot.objects.get(parent_lot=lot)
                assert child.lot_status == CarbureLot.PENDING
                assert GenericError.objects.filter(
                    lot=child, error=CarbureSanityCheckErrors.GHG_EL_NEG, is_blocking=False
                ).exists()
                assert not GenericError.objects.filter(lot=child, is_blocking=True).exists()

    def test_accept_blending(self):
        lot = self.create_draft(carbure_client_id=self.operator.id)
        lot = self.send_lot(lot)
        assert lot.lot_status == CarbureLot.PENDING
        assert lot.delivery_type == CarbureLot.UNKNOWN
        response = self.client.post(
            reverse("transactions-lots-accept-blending"),
            {"entity_id": self.operator.id, "selection": [lot.id]},
        )
        assert response.status_code == 200
        lot = CarbureLot.objects.get(id=lot.id)
        assert lot.lot_status == CarbureLot.ACCEPTED
        assert lot.delivery_type == CarbureLot.BLENDING

    def test_accept_export(self):
        lot = self.create_draft(carbure_client_id=self.operator.id)
        lot = self.send_lot(lot)
        assert lot.lot_status == CarbureLot.PENDING
        assert lot.delivery_type == CarbureLot.UNKNOWN
        response = self.client.post(
            reverse("transactions-lots-accept-export"),
            {"entity_id": self.operator.id, "selection": [lot.id]},
        )
        assert response.status_code == 200
        lot = CarbureLot.objects.get(id=lot.id)
        assert lot.lot_status == CarbureLot.ACCEPTED
        assert lot.delivery_type == CarbureLot.EXPORT

    def test_accept_direct_delivery(self):
        lot = self.create_draft(carbure_client_id=self.operator.id)
        lot = self.send_lot(lot)
        assert lot.lot_status == CarbureLot.PENDING
        assert lot.delivery_type == CarbureLot.UNKNOWN
        response = self.client.post(
            reverse("transactions-lots-accept-direct-delivery"),
            {"entity_id": self.operator.id, "selection": [lot.id]},
        )
        assert response.status_code == 200
        lot = CarbureLot.objects.get(id=lot.id)
        assert lot.lot_status == CarbureLot.ACCEPTED
        assert lot.delivery_type == CarbureLot.DIRECT
