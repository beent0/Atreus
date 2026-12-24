"""Serves the frontend's files so that browsers never run an old copy of one."""
from fastapi.staticfiles import StaticFiles


class FrontendFiles(StaticFiles):
    def file_response(self, full_path, *args, **kwargs):
        response = super().file_response(full_path, *args, **kwargs)
        # Browsers keep a copy but ask before using it; the ETag makes the answer a short 304.
        response.headers["Cache-Control"] = "no-cache"
        # Browsers refuse a module of any other type, and the host's MIME table may name one.
        if response.status_code != 304 and str(full_path).endswith(".js"):
            response.headers["Content-Type"] = "text/javascript; charset=utf-8"
        return response
