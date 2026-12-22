"""Build the benchmark suite: synthetic payloads shaped like common public APIs.

All names, addresses and numbers are invented. Expected answers are computed from the
payload by code, so no label depends on a model. Run: python benchmarks/generate.py
"""

from __future__ import annotations

import json
import random
from pathlib import Path

HERE = Path(__file__).parent
FIRST = "mira jonas petra odile ravi sanna tomas yuki farah nils ines bruno".split()
LAST = "falk ortega winters okafor lindt marsh ueda brandt silva novak".split()


def person(rng):
    return f"{rng.choice(FIRST)}-{rng.choice(LAST)}"


def hexid(rng, n=16):
    return "".join(rng.choice("0123456789abcdef") for _ in range(n))


def user(rng, login=None):
    login = login or person(rng)
    api = f"https://api.example.com/users/{login}"
    return {
        "login": login,
        "id": rng.randint(10**5, 10**7),
        "node_id": "U_" + hexid(rng),
        "avatar_url": f"https://avatars.example.com/u/{rng.randint(1, 10**6)}?v=4",
        "url": api,
        "followers_url": f"{api}/followers",
        "repos_url": f"{api}/repos",
        "type": "User",
        "site_admin": False,
    }


# ---------------------------------------------------------------- issue tracker
VERBS = ["Crash when", "Slow response when", "Wrong total when", "Blank page when", "Typo shown when"]
THINGS = ["saving a draft", "opening settings", "exporting to CSV", "rotating the phone",
          "searching with umlauts", "logging in twice", "pasting an image"]
LABELS = ["bug", "docs", "performance", "security", "ui"]
MILESTONES = ["Spring cleanup", "Mobile beta", "Public launch", "Autumn polish"]


def issues(rng):
    items = []
    titles = rng.sample([f"{v} {t}" for v in VERBS for t in THINGS], 4)
    people = rng.sample([f"{a}-{b}" for a in FIRST for b in LAST], 8)
    for i, number in enumerate(rng.sample(range(100, 999), 4)):
        base = f"https://api.example.com/repos/acme/shop/issues/{number}"
        items.append({
            "url": base, "html_url": f"https://example.com/acme/shop/issues/{number}",
            "comments_url": f"{base}/comments", "events_url": f"{base}/events",
            "id": rng.randint(10**8, 10**9), "node_id": "I_" + hexid(rng),
            "number": number, "title": titles[i], "user": user(rng, people[i]),
            "labels": [{"id": rng.randint(10**4, 10**6), "node_id": "LA_" + hexid(rng),
                        "name": name, "color": hexid(rng, 6), "default": name == "bug"}
                       for name in rng.sample(LABELS, rng.randint(1, 2))],
            "state": rng.choice(["open", "closed"]), "locked": False,
            "assignee": user(rng, people[i + 4]),
            "milestone": {"id": rng.randint(10**4, 10**6), "number": rng.randint(1, 9),
                          "title": rng.choice(MILESTONES), "state": "open",
                          "due_on": f"2026-{rng.randint(1, 12):02}-{rng.randint(1, 28):02}"},
            "comments": rng.randint(2, 40),
            "created_at": f"2026-{rng.randint(1, 6):02}-{rng.randint(1, 28):02}T09:12:00Z",
            "updated_at": f"2026-{rng.randint(7, 12):02}-{rng.randint(1, 28):02}T17:40:00Z",
            "author_association": "CONTRIBUTOR", "active_lock_reason": None,
            "reactions": {"url": f"{base}/reactions", "total_count": rng.randint(1, 30),
                          "+1": rng.randint(0, 9), "heart": rng.randint(0, 9)},
        })
    return {"total_count": 4, "incomplete_results": False, "items": items}


def issue_questions(rng, data):
    a = rng.choice(data["items"])
    label = rng.choice(a["labels"])["name"]
    having = [i["number"] for i in data["items"] if any(x["name"] == label for x in i["labels"])]
    n = a["number"]
    old = {
        "title": (f"What is the title of issue {n}?", "text", a["title"]),
        "author": (f"What is the login of the person who opened issue {n}?", "text", a["user"]["login"]),
        "comments": (f"How many comments does issue {n} have?", "number", a["comments"]),
        "label": (f"Which issue numbers have the label '{label}'?", "set", having),
    }
    new = {
        "assignee": (f"What is the login of the person assigned to issue {n}?", "text", a["assignee"]["login"]),
        "milestone": (f"What is the title of the milestone of issue {n}?", "text", a["milestone"]["title"]),
        "reactions": (f"How many reactions in total does issue {n} have?", "number", a["reactions"]["total_count"]),
    }
    return old, new


# ---------------------------------------------------------------- shop orders
GOODS = ["desk lamp", "tea kettle", "wool blanket", "bike pump", "notebook set", "plant pot", "wall clock"]
CITIES = ["Lisbon", "Graz", "Aarhus", "Ghent", "Turin", "Bergen", "Porto"]


def orders(rng):
    out = []
    for number in rng.sample(range(2000, 9999), 4):
        who = person(rng)
        lines = [{"id": rng.randint(10**9, 10**10), "variant_id": rng.randint(10**9, 10**10),
                  "sku": f"SKU-{rng.randint(100, 999)}", "title": good, "quantity": rng.randint(1, 9),
                  "price": f"{rng.randint(5, 90)}.{rng.choice(['00', '50', '90'])}",
                  "taxable": True, "gift_card": False, "vendor": "acme", "grams": rng.randint(100, 4000)}
                 for good in rng.sample(GOODS, 2)]
        subtotal = sum(float(x["price"]) * x["quantity"] for x in lines)
        out.append({
            "id": rng.randint(10**9, 10**10), "admin_graphql_api_id": "gid://shop/Order/" + hexid(rng),
            "order_number": number, "token": hexid(rng, 32), "currency": "EUR",
            "customer": {"id": rng.randint(10**6, 10**7), "name": who.replace("-", " ").title(),
                         "email": f"{who}@example.com", "verified_email": True, "tags": ""},
            "line_items": lines, "subtotal_price": f"{subtotal:.2f}", "shipping_price": "4.90",
            "total_price": f"{subtotal + 4.9:.2f}",
            "financial_status": rng.choice(["paid", "pending", "refunded"]),
            "fulfillment_status": rng.choice(["shipped", "unshipped"]),
            "shipping_address": {"address1": f"{rng.randint(1, 99)} Sample Street",
                                 "city": rng.choice(CITIES), "zip": str(rng.randint(10000, 99999)),
                                 "latitude": round(rng.uniform(38, 60), 4),
                                 "longitude": round(rng.uniform(-9, 15), 4)},
            "discount_codes": [{"code": rng.choice(["HELLO", "SUN", "FRIEND"]) + str(rng.randint(5, 30)),
                                "type": "percentage"}],
            "note": None, "source_name": "web", "landing_site": "/?ref=" + hexid(rng, 8),
            "browser_ip": "192.0.2." + str(rng.randint(1, 254)), "test": False,
        })
    out[0]["fulfillment_status"], out[1]["fulfillment_status"] = "unshipped", "shipped"
    rng.shuffle(out)
    return {"orders": out, "page_info": {"has_next_page": False, "cursor": hexid(rng, 24)}}


def order_questions(rng, data):
    a = rng.choice(data["orders"])
    line = rng.choice(a["line_items"])
    n = a["order_number"]
    waiting = [o["order_number"] for o in data["orders"] if o["fulfillment_status"] == "unshipped"]
    old = {
        "total": (f"What is the total price of order {n}, including shipping?", "number", float(a["total_price"])),
        "payment": (f"What is the payment status of order {n}?", "text", a["financial_status"]),
        "quantity": (f"How many units of '{line['title']}' are in order {n}?", "number", line["quantity"]),
        "unshipped": ("Which order numbers have not been shipped yet?", "set", waiting),
    }
    new = {
        "city": (f"To which city does order {n} ship?", "text", a["shipping_address"]["city"]),
        "discount": (f"Which discount code was used for order {n}?", "text", a["discount_codes"][0]["code"]),
        "customer": (f"What is the name of the customer who placed order {n}?", "text", a["customer"]["name"]),
    }
    return old, new


# ---------------------------------------------------------------- weather
SKY = ["clear sky", "light rain", "heavy snow", "thick fog", "thunderstorm", "drizzle", "overcast"]


def weather(rng):
    days, skies = [], rng.sample(SKY, 7)
    rain, start = rng.sample(range(1, 60), 7), rng.randint(1, 20)
    for i in range(7):
        low = rng.randint(-5, 14)
        days.append({
            "date": f"2026-11-{start + i:02}", "date_epoch": 1793491200 + 86400 * (start + i),
            "temp_min_c": low, "temp_max_c": low + rng.randint(3, 11),
            "temp_min_f": round(low * 1.8 + 32, 1), "feels_like_c": low + rng.randint(-3, 3),
            "condition": {"text": skies[i], "code": rng.randint(1000, 1299),
                          "icon": f"//cdn.example.com/weather/64x64/{rng.randint(100, 400)}.png"},
            "precipitation_mm": rain[i], "precipitation_in": round(rain[i] / 25.4, 2),
            "humidity": rng.randint(40, 98), "pressure_mb": rng.randint(980, 1040),
            "wind_gust_kph": rng.randint(20, 95), "wind_degree": rng.randint(0, 359),
            "uv_index": rng.randint(0, 8), "visibility_km": rng.randint(1, 20),
            "astro": {"sunrise": f"07:{rng.randint(10, 59)}", "sunset": f"16:{rng.randint(10, 59)}",
                      "moon_phase": "Waxing Crescent", "moon_illumination": rng.randint(0, 100)},
        })
    return {"location": {"name": rng.choice(CITIES), "tz_id": "Europe/Berlin", "lat": 50.1, "lon": 7.2,
                         "localtime_epoch": 1793491200},
            "units": "metric", "generation_ms": round(rng.random(), 4), "daily": days}


def weather_questions(rng, data):
    a = rng.choice(data["daily"])
    d = a["date"]
    wettest = max(data["daily"], key=lambda x: x["precipitation_mm"])["date"]
    old = {
        "max": (f"What is the maximum temperature in Celsius on {d}?", "number", a["temp_max_c"]),
        "sky": (f"What weather condition is forecast for {d}?", "text", a["condition"]["text"]),
        "wettest": ("Which date has the most precipitation? Answer as YYYY-MM-DD.", "text", wettest),
        "min": (f"What is the minimum temperature in Celsius on {d}?", "number", a["temp_min_c"]),
    }
    new = {
        "gust": (f"How strong are the wind gusts on {d}, in km/h?", "number", a["wind_gust_kph"]),
        "sunrise": (f"At what time is sunrise on {d}?", "text", a["astro"]["sunrise"]),
        "humidity": (f"What is the humidity on {d}, in percent?", "number", a["humidity"]),
    }
    return old, new


# ---------------------------------------------------------------- flights
AIRLINES = [("NA", "Nordic Arrow"), ("BL", "Blue Lantern"), ("SK", "Skylark Air"), ("VT", "Vento"), ("OR", "Orbit Jet")]
PLANES = ["Airbus A320neo", "Boeing 737-800", "Embraer E195", "Airbus A220-300"]


def flights(rng):
    offers = []
    prices = rng.sample(range(60, 480), 5)
    for i, (code, name) in enumerate(rng.sample(AIRLINES, 5)):
        hour, stops = rng.randint(5, 20), rng.randint(0, 2)
        offers.append({
            "type": "flight-offer", "id": hexid(rng, 20), "source": "GDS",
            "instant_ticketing_required": False, "last_ticketing_date": "2026-11-30",
            "flight_number": f"{code}{rng.randint(100, 999)}",
            "carrier": {"iata": code, "name": name, "logo": f"https://img.example.com/logos/{code}.svg"},
            "departure": {"iata": "CGN", "terminal": str(rng.randint(1, 2)), "time": f"{hour:02}:{rng.randint(10, 59)}"},
            "arrival": {"iata": "LIS", "terminal": str(rng.randint(1, 2)), "time": f"{hour + 3:02}:{rng.randint(10, 59)}"},
            "stops": stops, "duration": f"PT{rng.randint(2, 7)}H{rng.randint(1, 59)}M",
            "aircraft": rng.choice(PLANES),
            "price": {"amount": prices[i], "currency": "EUR", "base": prices[i] - 30, "taxes": 30,
                      "fare_basis": hexid(rng, 8).upper()},
            "baggage": {"cabin_kg": 8, "checked_kg": rng.choice([0, 15, 20, 23, 32])},
            "seats_left": rng.randint(1, 9), "co2_kg": rng.randint(110, 320),
            "booking_token": hexid(rng, 40),
        })
    return {"meta": {"request_id": hexid(rng, 32), "took_ms": rng.randint(80, 900)}, "offers": offers}


def flight_questions(rng, data):
    a = rng.choice(data["offers"])
    f = a["flight_number"]
    cheapest = min(data["offers"], key=lambda x: x["price"]["amount"])["flight_number"]
    old = {
        "cheapest": ("What is the flight number of the cheapest offer?", "text", cheapest),
        "airline": (f"What is the name of the airline that operates flight {f}?", "text", a["carrier"]["name"]),
        "departure": (f"At what time does flight {f} depart?", "text", a["departure"]["time"]),
        "stops": (f"How many stops does flight {f} have?", "number", a["stops"]),
    }
    new = {
        "aircraft": (f"What aircraft is used for flight {f}?", "text", a["aircraft"]),
        "bag": (f"How many kg of checked baggage are included with flight {f}?", "number", a["baggage"]["checked_kg"]),
        "co2": (f"How many kg of CO2 does flight {f} emit?", "number", a["co2_kg"]),
    }
    return old, new


TOOLS = {
    "list_issues": (issues, issue_questions, {"repo": "acme/shop"}),
    "list_orders": (orders, order_questions, {"limit": 4}),
    "get_forecast": (weather, weather_questions, {"days": 7}),
    "search_flights": (flights, flight_questions, {"from": "CGN", "to": "LIS"}),
}
# Payloads 2 to 4 were the test set of round 1. Its results led to a new omission note, tuned on
# "dev" only, so the final test set uses payloads that nobody had looked at.
TRAIN_PAYLOADS, TEST_PAYLOADS = (0, 1), (5, 6, 7)


def build():
    payloads, cases = {}, []
    for tool, (make, ask, args) in TOOLS.items():
        for n in TRAIN_PAYLOADS + TEST_PAYLOADS:
            rng = random.Random(f"{tool}-{n}")
            data, name = make(rng), f"payloads/{tool}-{n}.json"
            payloads[name] = data
            old, new = ask(rng, data)
            names = ("train", "dev") if n in TRAIN_PAYLOADS else ("seen_kind", "new_kind")
            splits = zip(names, (old, new), strict=True)
            for split, questions in splits:
                for kind, (question, check, value) in questions.items():
                    cases.append({"id": f"{tool}-{n}-{kind}", "split": split, "tool": tool, "args": args,
                                  "question": question, "response_file": name,
                                  "expect": {"type": check, "value": value}})
    return payloads, cases


def main():
    payloads, cases = build()
    (HERE / "payloads").mkdir(exist_ok=True)
    for name, data in payloads.items():
        (HERE / name).write_text(json.dumps(data, indent=1) + "\n", "utf-8")
    (HERE / "suite.jsonl").write_text("".join(json.dumps(c) + "\n" for c in cases), "utf-8")
    print(f"{len(payloads)} payloads, {len(cases)} cases")


if __name__ == "__main__":
    main()
