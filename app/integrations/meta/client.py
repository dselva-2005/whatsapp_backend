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
            raise MetaAPIError(
                f"Meta message request failed: {exc}"
            ) from exc
