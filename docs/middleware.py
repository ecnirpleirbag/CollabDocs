import time


class RequestLoggingMiddleware:
    """Logs HTTP method, path, status code, and duration in ms for every request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start_time = time.perf_counter()
        response = self.get_response(request)
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        print(
            f"[{request.method}] {request.path} -> {response.status_code} "
            f"({elapsed_ms:.2f} ms)"
        )
        return response
