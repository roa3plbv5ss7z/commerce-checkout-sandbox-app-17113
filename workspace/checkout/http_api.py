"""Transport-neutral HTTP API surface for the checkout service.

Handlers take a method, a path and a decoded JSON body, and return a
status code with a JSON-ready dict. Keeping the transport out of this
module means the offline tests and demo exercise the same routing and
error mapping that a real server adapter would expose, with no socket
code in the candidate workspace.

Routes cover catalog reads, cart mutation, quoting, reservation, order
placement, shipment, refund, price protection and the payment callback
webhook. Errors map KeyError to 404 and ValueError to 422, and the
callback route reports duplicate deliveries without crediting again.
"""

import json


class CheckoutApi:
    def __init__(self, engine):
        self.engine = engine
        self.routes = [
            ("GET", "/health", self._health),
            ("GET", "/catalog", self._catalog),
            ("POST", "/carts/items", self._add_item),
            ("POST", "/quotes", self._quote),
            ("POST", "/promotions", self._register_promo),
            ("POST", "/reservations", self._reserve),
            ("POST", "/orders", self._place_order),
            ("GET", "/orders/detail", self._get_order),
            ("POST", "/orders/ship", self._ship),
            ("POST", "/orders/refund", self._refund),
            ("POST", "/orders/price-protection", self._price_protection),
            ("POST", "/webhooks/payment-callback", self._callback),
            ("GET", "/events", self._events),
        ]

    def handle(self, method, path, body=None):
        body = body or {}
        for route_method, route_path, handler in self.routes:
            if route_method == method and route_path == path:
                try:
                    return 200, handler(body)
                except KeyError as exc:
                    return 404, {"error": "not_found", "detail": str(exc)}
                except ValueError as exc:
                    return 422, {"error": "invalid_request",
                                 "detail": str(exc)}
                except NotImplementedError as exc:
                    return 501, {"error": "not_implemented",
                                 "detail": str(exc)}
        return 404, {"error": "not_found", "detail": "no route %s %s"
                     % (method, path)}

    def handle_json(self, method, path, raw_body):
        try:
            body = json.loads(raw_body) if raw_body else {}
        except ValueError:
            return 400, json.dumps({"error": "bad_json"})
        status, payload = self.handle(method, path, body)
        return status, json.dumps(payload, sort_keys=True)

    def _health(self, body):
        return {"status": "ok", "now": self.engine.now}

    def _catalog(self, body):
        return {"products": self.engine.catalog}

    def _add_item(self, body):
        cart = self.engine.add_to_cart(body["cart_id"], body["sku"],
                                       body["qty"])
        return {"cart_id": body["cart_id"], "items": cart}

    def _quote(self, body):
        return self.engine.quote(body["cart_id"],
                                 promo_codes=tuple(body.get("promo_codes", ())),
                                 coupon_cents=body.get("coupon_cents", 0))

    def _register_promo(self, body):
        self.engine.register_promo(
            body["code"], body["kind"],
            category=body.get("category"), bps=body.get("bps", 0),
            threshold_cents=body.get("threshold_cents", 0),
            off_cents=body.get("off_cents", 0))
        return {"registered": body["code"]}

    def _reserve(self, body):
        reservation_id = self.engine.reserve(body["cart_id"],
                                             body["ttl_seconds"])
        return {"reservation_id": reservation_id}

    def _place_order(self, body):
        order_id = self.engine.place_order(
            body["cart_id"],
            promo_codes=tuple(body.get("promo_codes", ())),
            coupon_cents=body.get("coupon_cents", 0),
            reservation_id=body.get("reservation_id"))
        return {"order_id": order_id}

    def _get_order(self, body):
        return self.engine.get_order(body["order_id"])

    def _ship(self, body):
        parcel_id = self.engine.ship(body["order_id"], body["items"])
        return {"parcel_id": parcel_id}

    def _refund(self, body):
        return self.engine.refund(body["order_id"], body["sku"], body["qty"],
                                  parcel_id=body.get("parcel_id"))

    def _price_protection(self, body):
        amount = self.engine.claim_price_protection(body["order_id"])
        return {"order_id": body["order_id"], "amount_cents": amount}

    def _callback(self, body):
        return self.engine.record_payment_callback(
            body["order_id"], body["txn_id"], body["amount_cents"])

    def _events(self, body):
        return {"events": self.engine.get_events()}
