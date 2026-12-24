def format_shipping_distance(minimum: int, maximum: int | None) -> str:
    if maximum is None:
        return f"> {minimum} km"
    if minimum == maximum:
        return f"{minimum} km"
    return f"{minimum} - {maximum} km"
