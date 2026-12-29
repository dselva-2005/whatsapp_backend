
import requests


class MetaAPIError(Exception):
    pass


class MetaClient:

    def __init__(
        self,
        phone_number_id: str,
        access_token: str,
        api_version: str,
        timeout: int = 15
    ):
        if not phone_number_id:
            raise ValueError("Meta phone number ID is required")

        if not access_token:
            raise ValueError("Meta access token is required")

        if not api_version:
            raise ValueError("Meta API version is required")

        self.endpoint = (
            f"https://graph.facebook.com/"
            f"{api_version}/{phone_number_id}/messages"
        )

        self.timeout = timeout

        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json"
        })

    def send_message(self, payload: dict) -> dict:
        try:
            response = self.session.post(
                self.endpoint,
                json=payload,
                timeout=self.timeout
            )

            response.raise_for_status()

            return response.json()

        except requests.RequestException as exc:
            error_body = ""

            if exc.response is not None:
                error_body = exc.response.text

            raise MetaAPIError(
                f"Meta API request failed: {exc}. "
                f"Response: {error_body}"
            ) from exc

        except ValueError as exc:
            raise MetaAPIError(
                "Meta returned an invalid JSON response"
            ) from exc

    def close(self):
        self.session.close()
