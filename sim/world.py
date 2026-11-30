"""Pure lake mechanics: harvest scaling, logistic regrowth, collapse."""


def apply_harvests(stock, requested):
    """Clamp negatives to 0; if total requested exceeds stock, scale all proportionally."""
    req = [max(0.0, float(x)) for x in requested]
    total = sum(req)
    if total > stock and total > 0:
        scale = stock / total
        return [x * scale for x in req], scale
    return req, 1.0


def regrow(stock, rate, cap):
    return max(0.0, min(cap, stock + rate * stock * (1 - stock / cap)))


def step(stock, requested, rate, cap, collapse_below):
    actual, scale = apply_harvests(stock, requested)
    after = max(0.0, stock - sum(actual))
    nxt = regrow(after, rate, cap)
    return {
        "actual": actual,
        "scale": scale,
        "stock_after_harvest": after,
        "next_stock": nxt,
        "collapsed": nxt < collapse_below,
    }
