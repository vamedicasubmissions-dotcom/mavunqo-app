import math


def haversine_km(origin_lat, origin_lng, destination_lat, destination_lng):
    """Return straight-line kilometers, or None when a complete pin pair is unavailable."""
    values = (origin_lat, origin_lng, destination_lat, destination_lng)
    if any(value is None or value == "" for value in values):
        return None
    try:
        o_lat, o_lng, d_lat, d_lng = (float(value) for value in values)
    except (TypeError, ValueError):
        return None
    earth_km = 6371.0
    phi1, phi2 = math.radians(o_lat), math.radians(d_lat)
    dphi = math.radians(d_lat - o_lat)
    dlambda = math.radians(d_lng - o_lng)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * earth_km * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def calculate_delivery_compensation(
    origin_lat,
    origin_lng,
    destination_lat,
    destination_lng,
    *,
    base_pay=100.0,
    included_km=3.0,
    extra_per_km=25.0,
    rain_pay=0.0,
    long_trip_threshold_km=8.0,
    return_per_km=25.0,
):
    """Calculate the customer delivery charge and the driver's pre-tip trip earnings.

    Missing pins retain the legacy base rate. Only a measured trip beyond the
    threshold is blocked for dispatcher review.
    Trips over the long-trip threshold receive a return allowance for each full/partial
    kilometer beyond the threshold and require explicit dispatcher approval.
    """
    distance = haversine_km(origin_lat, origin_lng, destination_lat, destination_lng)
    distance_known = distance is not None
    extra_km = max(0, math.ceil((distance or 0.0) - float(included_km))) if distance_known else 0
    return_km = max(0, math.ceil((distance or 0.0) - float(long_trip_threshold_km))) if distance_known else 0
    distance_pay = round(extra_km * float(extra_per_km), 2)
    return_pay = round(return_km * float(return_per_km), 2)
    base = round(float(base_pay), 2)
    hazard = round(max(0.0, float(rain_pay)), 2)
    total = round(base + distance_pay + return_pay + hazard, 2)
    return {
        "distance_km": round(distance, 3) if distance_known else None,
        "distance_known": distance_known,
        "included_km": float(included_km),
        "extra_km": extra_km,
        "return_km": return_km,
        "base_pay": base,
        "distance_pay": distance_pay,
        "return_pay": return_pay,
        "rain_pay": hazard,
        "driver_trip_pay": total,
        "delivery_fee": total,
        "requires_review": distance_known and distance > float(long_trip_threshold_km),
        "review_reason": (
            "missing_delivery_pins" if not distance_known
            else ("long_trip" if distance > float(long_trip_threshold_km) else None)
        ),
    }
