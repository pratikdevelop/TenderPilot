import pytest
from django.test import Client
from django.urls import reverse


def test_liveness_endpoint_returns_ok():
    response = Client().get(reverse("health-live"))
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


@pytest.mark.django_db
def test_readiness_endpoint_returns_ok_with_test_database():
    response = Client().get(reverse("health-ready"))
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
