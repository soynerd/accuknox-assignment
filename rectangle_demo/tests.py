"""Tests for the custom Rectangle class, HTML view, and JSON API."""

import json

from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse

from .rectangle import Rectangle


class RectangleClassTests(SimpleTestCase):
    def test_iteration_order_and_exact_format(self):
        rect = Rectangle(length=10, width=5)
        self.assertEqual(list(rect), [{"length": 10}, {"width": 5}])

    def test_positional_initialization_and_repr(self):
        rect = Rectangle(7, 3)
        self.assertEqual(rect.length, 7)
        self.assertEqual(rect.width, 3)
        self.assertEqual(repr(rect), "Rectangle(length=7, width=3)")

    def test_instance_is_reusable_across_multiple_iterations(self):
        rect = Rectangle(12, 4)
        first = list(rect)
        second = list(rect)
        self.assertEqual(first, [{"length": 12}, {"width": 4}])
        self.assertEqual(second, [{"length": 12}, {"width": 4}])

    def test_large_positive_integers(self):
        rect = Rectangle(10**9, 10**6)
        self.assertEqual(list(rect), [{"length": 10**9}, {"width": 10**6}])

    def test_missing_arguments_raise_type_error(self):
        with self.assertRaises(TypeError):
            Rectangle()  # type: ignore[call-arg]
        with self.assertRaises(TypeError):
            Rectangle(10)  # type: ignore[call-arg]

    def test_non_integer_and_bool_arguments_raise_type_error(self):
        invalid_values = [1.5, "10", None, [10], True, False]
        for value in invalid_values:
            with self.subTest(length=value):
                with self.assertRaises(TypeError):
                    Rectangle(value, 5)  # type: ignore[arg-type]
            with self.subTest(width=value):
                with self.assertRaises(TypeError):
                    Rectangle(10, value)  # type: ignore[arg-type]

    def test_zero_and_negative_values_raise_value_error(self):
        for value in [0, -1, -100]:
            with self.subTest(length=value):
                with self.assertRaises(ValueError):
                    Rectangle(value, 5)
            with self.subTest(width=value):
                with self.assertRaises(ValueError):
                    Rectangle(10, value)


class RectangleViewsAndApiTests(TestCase):
    def test_html_view_get_and_valid_post(self):
        url = reverse("rectangle_demo:index")
        get_res = self.client.get(url)
        self.assertEqual(get_res.status_code, 200)
        self.assertContains(get_res, "Rectangle(length=10, width=5)")
        self.assertContains(get_res, "{&#x27;length&#x27;: 10}")
        self.assertContains(get_res, "{&#x27;width&#x27;: 5}")

        post_res = self.client.post(url, {"length": 25, "width": 8})
        self.assertEqual(post_res.status_code, 200)
        self.assertContains(post_res, "Rectangle(length=25, width=8)")
        self.assertContains(post_res, "{&#x27;length&#x27;: 25}")
        self.assertContains(post_res, "{&#x27;width&#x27;: 8}")

    def test_html_view_invalid_inputs(self):
        url = reverse("rectangle_demo:index")
        for data in [
            {"length": 0, "width": 5},
            {"length": -3, "width": 5},
            {"length": "3.5", "width": 5},
            {"length": "abc", "width": 5},
            {"length": "", "width": ""},
        ]:
            res = self.client.post(url, data)
            self.assertEqual(res.status_code, 200)
            self.assertContains(res, "field-errors")

    def test_api_iterate_valid_and_invalid(self):
        url = reverse("rectangle_api:iterate")
        res = self.client.post(
            url,
            data=json.dumps({"length": 15, "width": 4}),
            content_type="application/json",
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["items"], [{"length": 15}, {"width": 4}])
        self.assertEqual(data["second_pass_items"], [{"length": 15}, {"width": 4}])
        self.assertTrue(data["reusable"])
        self.assertEqual(data["repr"], "Rectangle(length=15, width=4)")

        for body in [
            "",
            "{invalid",
            "[10, 5]",
            json.dumps({"length": 10}),
            json.dumps({"width": 5}),
            json.dumps({"length": True, "width": 5}),
            json.dumps({"length": 10.5, "width": 5}),
            json.dumps({"length": "10", "width": 5}),
            json.dumps({"length": 0, "width": 5}),
            json.dumps({"length": 10, "width": -2}),
        ]:
            bad = self.client.post(url, data=body, content_type="application/json")
            self.assertEqual(bad.status_code, 400, msg=f"Expected 400 for body={body!r}")

        self.assertEqual(self.client.get(url).status_code, 405)

    def test_csrf_protection_enforced(self):
        csrf_client = Client(enforce_csrf_checks=True)
        self.assertEqual(
            csrf_client.post(
                reverse("rectangle_demo:index"), {"length": 10, "width": 5}
            ).status_code,
            403,
        )
        self.assertEqual(
            csrf_client.post(
                reverse("rectangle_api:iterate"),
                data=json.dumps({"length": 10, "width": 5}),
                content_type="application/json",
            ).status_code,
            403,
        )
