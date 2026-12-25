"""Read-only OAuth adapters. Only fixed provider origins receive bearer headers."""

import base64
import hashlib
import os
import re
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode, urlsplit
from zoneinfo import ZoneInfo

import httpx
from cryptography.fernet import Fernet, MultiFernet

from database import now

YT = "https://www.googleapis.com/auth/youtube.readonly"
ANALYTICS = "https://www.googleapis.com/auth/yt-analytics.readonly"
BASIC = "instagram_business_basic"
INSIGHTS = "instagram_business_manage_insights"
PACIFIC = ZoneInfo("America/Los_Angeles")
DAY = timedelta(days=1)


class ProviderError(Exception):
    def __init__(self, code="provider_error", retry=0):
        super().__init__(code)
        self.code, self.retry = code, retry


def vault():
    keys = os.getenv("TOKEN_ENCRYPTION_KEY", "").split(",")
    return MultiFernet([Fernet(key.strip()) for key in keys])


def single(data):
    if "data" in data:
        if len(data["data"]) != 1:
            raise ProviderError("account_unavailable")
        return data["data"][0]
    return data


def check_id(value):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", str(value or "")):
        raise ProviderError("invalid_identity")
    return str(value)


def retry_delay(value):
    if value.isdecimal() and len(value) < 9:
        return int(value)
    try:
        return max(0, int((parsedate_to_datetime(value) - now()).total_seconds()) + 1)
    except (ValueError, TypeError, OverflowError):
        return 0


def token_result(data, refresh=None, lifetime=3600):
    if not data.get("access_token"):
        raise ProviderError("reauth_required")
    return (
        {
            "access": data["access_token"],
            "refresh": data.get("refresh_token") or refresh,
        },
        now() + timedelta(seconds=int(data.get("expires_in", lifetime))),
    )


class Provider:
    def __init__(self, origin):
        prefix = self.prefix
        self.client = os.getenv(
            prefix + "_CLIENT_ID" if prefix == "GOOGLE" else "META_APP_ID"
        )
        self.secret = os.getenv(
            prefix + "_CLIENT_SECRET" if prefix == "GOOGLE" else "META_APP_SECRET"
        )
        self.redirect = os.getenv(prefix + "_REDIRECT_URI")
        self.expected = origin + "/api/v1/social/" + self.name + "/callback"
        self.requests = 0
        self.warning = None

    def setup(self):
        if not self.client or not self.secret or self.redirect != self.expected:
            return "client_config"
        if self.name == "instagram" and urlsplit(self.redirect).scheme != "https":
            return "https_required"
        try:
            vault()
        except (ValueError, TypeError):
            return "encryption_key"
        return None

    def authorize(self, state, verifier):
        params = dict(
            client_id=self.client,
            redirect_uri=self.redirect,
            response_type="code",
            state=state,
        )
        if self.name == "youtube":
            challenge = (
                base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
                .rstrip(b"=")
                .decode()
            )
            params.update(
                scope=" ".join(self.scopes),
                access_type="offline",
                prompt="select_account consent",
                code_challenge=challenge,
                code_challenge_method="S256",
            )
        else:
            params.update(
                scope=",".join(self.scopes), enable_fb_login="0", force_reauth="true"
            )
        return self.auth + "?" + urlencode(params)

    def call(self, url, token=None, method="GET", **kwargs):
        self.requests += 1
        headers = {"Authorization": "Bearer " + token} if token else {}
        try:
            response = httpx.request(
                method,
                url,
                headers=headers,
                timeout=10,
                follow_redirects=False,
                trust_env=False,
                **kwargs,
            )
            try:
                body = response.json() if response.content else {}
            except ValueError:
                body = {}
            if response.is_success and isinstance(body, dict):
                return body
            status = response.status_code
            err = body.get("error", {}) if isinstance(body, dict) else {}
            detail = err if isinstance(err, dict) else {}
            reasons = {
                x.get("reason") for x in detail.get("errors", []) if isinstance(x, dict)
            }
            if (
                status == 429
                or detail.get("code") in (4, 17, 32, 613)
                or reasons
                & {
                    "quotaExceeded",
                    "rateLimitExceeded",
                    "userRateLimitExceeded",
                    "dailyLimitExceeded",
                }
            ):
                raise ProviderError(
                    "rate_limited", retry_delay(response.headers.get("Retry-After", ""))
                )
            if status == 401 or err == "invalid_grant" or detail.get("code") == 190:
                raise ProviderError("reauth_required")
            if status == 403 or detail.get("code") in (10, 200):
                raise ProviderError("limited_permissions")
            if status == 400:
                raise ProviderError("unsupported_request")
            raise ProviderError(
                "provider_error", retry_delay(response.headers.get("Retry-After", ""))
            )
        except httpx.HTTPError:
            raise ProviderError("network_error") from None

    def optional(self, *args, **kwargs):
        try:
            return self.call(*args, **kwargs)
        except ProviderError as exc:
            if exc.code not in ("limited_permissions", "unsupported_request"):
                raise
            if not self.warning or exc.code == "limited_permissions":
                self.warning = exc.code
            return {}

    def exchange(self, code, verifier):
        form = dict(
            client_id=self.client,
            client_secret=self.secret,
            code=code,
            redirect_uri=self.redirect,
            grant_type="authorization_code",
        )
        if self.name == "youtube":
            form["code_verifier"] = verifier
        payload = (
            {"data": form}
            if self.name == "youtube"
            else {"files": {k: (None, v) for k, v in form.items()}}
        )
        result = single(self.call(self.token_url, method="POST", **payload))
        granted = result.get("scope") or result.get("permissions") or []
        if isinstance(granted, str):
            granted = granted.replace(",", " ").split()
        scopes = [scope for scope in self.scopes if scope in granted]
        if self.scopes[0] not in scopes:
            raise ProviderError("limited_permissions")
        return (*token_result(result), scopes)

    def pages(self, token, profile, cursor, detail):
        # Refresh the newest page and advance one historical page each run.
        rows, first = self.list_media(token, profile, None, detail)
        marker = cursor or first
        if marker and first:
            try:
                older, marker = self.list_media(token, profile, marker, False)
                rows.extend(older)
            except ProviderError as exc:
                if not cursor or exc.code != "unsupported_request":
                    raise
                marker = first
        return {item["external_id"]: item for item in rows}, marker


class YouTube(Provider):
    prefix = "GOOGLE"
    name = "youtube"
    scopes = (YT, ANALYTICS)
    auth = "https://accounts.google.com/o/oauth2/v2/auth"
    token_url = "https://oauth2.googleapis.com/token"
    api = "https://www.googleapis.com/youtube/v3/"

    def refresh(self, credentials):
        if not credentials["refresh"]:
            raise ProviderError("reauth_required")
        result = self.call(
            self.token_url,
            method="POST",
            data=dict(
                client_id=self.client,
                client_secret=self.secret,
                refresh_token=credentials["refresh"],
                grant_type="refresh_token",
            ),
        )
        return token_result(result, credentials["refresh"])

    def account(self, token):
        data = self.call(
            self.api + "channels",
            token,
            params=dict(mine="true", part="snippet,statistics,contentDetails"),
        )
        if len(data.get("items", [])) != 1 or data.get("nextPageToken"):
            raise ProviderError("select_one_channel")
        item = data["items"][0]
        info = item["snippet"]
        stats = item.get("statistics", {})
        return dict(
            external_id=check_id(item["id"]),
            name=info["title"],
            username=info.get("customUrl"),
            avatar=info.get("thumbnails", {}).get("default", {}).get("url"),
            uploads=item.get("contentDetails", {})
            .get("relatedPlaylists", {})
            .get("uploads"),
            metrics=dict(
                subscribers=None
                if stats.get("hiddenSubscriberCount")
                else stats.get("subscriberCount"),
                views=stats.get("viewCount"),
                posts=stats.get("videoCount"),
            ),
        )

    def list_media(self, token, profile, cursor, detail):
        if not profile["uploads"]:
            return [], None
        params = dict(
            playlistId=profile["uploads"], part="contentDetails", maxResults=50
        )
        if cursor:
            params["pageToken"] = cursor
        data = self.call(self.api + "playlistItems", token, params=params)
        ids = [
            i["contentDetails"]["videoId"]
            for i in data.get("items", [])
            if i.get("contentDetails", {}).get("videoId")
        ]
        if not ids:
            return [], data.get("nextPageToken")
        result = self.call(
            self.api + "videos",
            token,
            params=dict(part="snippet,status,statistics", id=",".join(ids)),
        )
        rows = []
        for item in result.get("items", []):
            s = item["snippet"]
            if s.get("channelId") != profile["external_id"]:
                continue
            stats = item.get("statistics", {})
            key = check_id(item["id"])
            rows.append(
                dict(
                    external_id=key,
                    title=s["title"],
                    url="https://www.youtube.com/watch?v=" + key,
                    kind="VIDEO",
                    published=s.get("publishedAt"),
                    status=item.get("status", {}).get("privacyStatus", "unknown"),
                    metrics=dict(
                        views=stats.get("viewCount"),
                        likes=stats.get("likeCount"),
                        comments=stats.get("commentCount"),
                    ),
                )
            )
        return rows, data.get("nextPageToken")

    def fetch_metrics(self, token, profile):
        end = (
            now().astimezone(PACIFIC).replace(hour=0, minute=0, second=0, microsecond=0)
        )
        params = dict(
            ids="channel==MINE",
            startDate=(end - 90 * DAY).date().isoformat(),
            endDate=(end - DAY).date().isoformat(),
        )
        endpoint = "https://youtubeanalytics.googleapis.com/v2/reports"
        keys = "views,engagedViews,estimatedMinutesWatched,averageViewDuration,subscribersGained,subscribersLost,likes,comments,shares"
        data = self.optional(
            endpoint,
            token,
            params=dict(params, dimensions="day", metrics=keys, sort="day"),
        )
        if not data and self.warning == "unsupported_request":
            data = self.optional(
                endpoint,
                token,
                params=dict(
                    params,
                    dimensions="day",
                    metrics=keys.replace("engagedViews,", ""),
                    sort="day",
                ),
            )
        headers = [h["name"] for h in data.get("columnHeaders", [])]
        for row in data.get("rows", []):
            values = dict(zip(headers, row, strict=True))
            start = datetime.fromisoformat(values.pop("day")).replace(tzinfo=PACIFIC)
            yield start, start + DAY, values
        traffic = self.optional(
            endpoint,
            token,
            params=dict(params, dimensions="insightTrafficSourceType", metrics="views"),
        )
        if traffic.get("rows"):
            yield end - 90 * DAY, end, {"traffic_" + k: v for k, v in traffic["rows"]}

    def revoke(self, credentials):
        self.call(
            "https://oauth2.googleapis.com/revoke",
            method="POST",
            data={"token": credentials["refresh"] or credentials["access"]},
        )


class Instagram(Provider):
    prefix = "META"
    name = "instagram"
    scopes = (BASIC, INSIGHTS)
    auth = "https://www.instagram.com/oauth/authorize"
    token_url = "https://api.instagram.com/oauth/access_token"
    api = "https://graph.instagram.com/v27.0/"

    def refresh(self, credentials):
        # Meta's documented long-lived flow puts credentials in GET URLs.
        # Keep the short-lived grant and require a new consent instead.
        raise ProviderError("reauth_required")

    def account(self, token):
        item = single(
            self.call(
                self.api + "me",
                token,
                params={
                    "fields": "user_id,username,name,account_type,profile_picture_url,followers_count,media_count"
                },
            )
        )
        if item.get("account_type", "").upper() not in (
            "BUSINESS",
            "MEDIA_CREATOR",
            "CREATOR",
        ):
            raise ProviderError("professional_required")
        return dict(
            external_id=check_id(item["user_id"]),
            name=item.get("name") or item["username"],
            username=item["username"],
            avatar=item.get("profile_picture_url"),
            metrics=dict(
                followers=item.get("followers_count"), posts=item.get("media_count")
            ),
        )

    def list_media(self, token, profile, cursor, detail):
        params = dict(
            fields="id,caption,media_type,permalink,timestamp,like_count,comments_count",
            limit=25,
        )
        if cursor:
            params["after"] = cursor
        data = self.call(
            self.api + profile["external_id"] + "/media", token, params=params
        )
        rows = []
        for item in data.get("data", []):
            key = check_id(item["id"])
            metrics = dict(
                likes=item.get("like_count"), comments=item.get("comments_count")
            )
            if detail and len(rows) < 10 and self.warning != "limited_permissions":
                extra = self.optional(
                    self.api + key + "/insights",
                    token,
                    params={"metric": "views,reach,total_interactions,shares,saved"},
                )
                if not extra and self.warning == "unsupported_request":
                    extra = self.optional(
                        self.api + key + "/insights",
                        token,
                        params={"metric": "views,total_interactions"},
                    )
                stats = {
                    m["name"]: m["values"][0].get("value")
                    for m in extra.get("data", [])
                    if m.get("values")
                }
                metrics.update(
                    {
                        k: stats.get(k)
                        for k in (
                            "views",
                            "reach",
                            "total_interactions",
                            "shares",
                            "saved",
                        )
                    }
                )
            link = item.get("permalink", "")
            rows.append(
                dict(
                    external_id=key,
                    title=item.get("caption") or item["media_type"],
                    url=link if link.startswith("https://www.instagram.com/") else None,
                    kind=item["media_type"],
                    published=item.get("timestamp"),
                    status="public",
                    metrics=metrics,
                )
            )
        paging = data.get("paging", {})
        return rows, paging.get("cursors", {}).get("after") if paging.get(
            "next"
        ) else None

    def fetch_metrics(self, token, profile):
        endpoint = self.api + profile["external_id"] + "/insights"
        today = now().astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        for days, offset in ((7, 0), (30, 0), (30, 30), (30, 60)):
            end = today - offset * DAY
            start = end - days * DAY
            params = dict(
                period="day",
                metric_type="total_value",
                since=int(start.timestamp()),
                until=int(end.timestamp()),
                metric="views,reach,total_interactions",
            )
            data = self.optional(endpoint, token, params=params)
            if not data and self.warning == "unsupported_request":
                params["metric"] = "views,total_interactions"
                data = self.optional(endpoint, token, params=params)
            metrics = {
                m["name"]: m.get("total_value", {}).get("value")
                for m in data.get("data", [])
            }
            yield (
                start,
                end,
                {k: metrics.get(k) for k in ("views", "reach", "total_interactions")},
            )
            if self.warning == "limited_permissions" or (days == 30 and not metrics):
                break

    def revoke(self, credentials):
        raise ProviderError("manual_revocation")


PROVIDERS = {"youtube": YouTube, "instagram": Instagram}


class UnifiedInstagram(Instagram):
    """Meta dashboard system-user token, bound to one verified Instagram ID."""

    api = "https://graph.facebook.com/v27.0/"
    scopes = ("instagram_basic", "instagram_manage_insights")

    def __init__(self, origin, account_id=None):
        super().__init__(origin)
        self.account_id = account_id

    def setup(self):
        try:
            vault()
        except (ValueError, TypeError):
            return "encryption_key"
        return None

    def verify(self, token, username):
        params = {"fields": "id,username", "limit": 100}
        for _ in range(5):
            page = self.call(
                self.api + "me/assigned_instagram_accounts", token, params=params
            )
            for item in page.get("data", []):
                if item.get("username", "").lower() == username:
                    self.account_id = check_id(item["id"])
                    profile = self.account(token)
                    if profile["username"].lower() != username:
                        raise ProviderError("different_account")
                    self.call(
                        self.api + self.account_id + "/insights",
                        token,
                        params={
                            "metric": "views",
                            "period": "day",
                            "metric_type": "total_value",
                        },
                    )
                    return profile
            paging = page.get("paging", {})
            cursor = paging.get("cursors", {}).get("after")
            if not cursor or not paging.get("next"):
                break
            params["after"] = cursor
        raise ProviderError("account_not_assigned")

    def account(self, token):
        item = self.call(
            self.api + check_id(self.account_id),
            token,
            params={
                "fields": "id,username,name,profile_picture_url,followers_count,media_count"
            },
        )
        if check_id(item["id"]) != self.account_id:
            raise ProviderError("different_account")
        return dict(
            external_id=self.account_id,
            name=item.get("name") or item["username"],
            username=item["username"],
            avatar=item.get("profile_picture_url"),
            metrics=dict(
                followers=item.get("followers_count"), posts=item.get("media_count")
            ),
        )


def is_unified(a):
    return a.provider == "instagram" and UnifiedInstagram.scopes[0] in a.scopes


def adapter(a, origin):
    if is_unified(a):
        return UnifiedInstagram(origin, a.external_id)
    return PROVIDERS[a.provider](origin)
