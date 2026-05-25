import os
import sys
from dataclasses import dataclass
from typing import Dict, Iterable, List, Set

import requests
from ldap3 import ALL, Connection, Server, SUBTREE


GITLAB_ACCESS = {
    "guest": 10,
    "reporter": 20,
    "developer": 30,
    "maintainer": 40,
    "owner": 50,
}


@dataclass(frozen=True)
class GroupMapping:
    ldap_cn: str
    gitlab_group: str
    access: str


GROUP_MAPPINGS = [
    GroupMapping("horizon-platform-admins", "platform-admins", "owner"),
    GroupMapping("horizon-developers", "developers", "developer"),
    GroupMapping("horizon-qa", "qa", "reporter"),
    GroupMapping("horizon-release-managers", "release-managers", "maintainer"),
    GroupMapping("horizon-viewers", "viewers", "guest"),
]


class GitLabClient:
    def __init__(self, url: str, token: str) -> None:
        self.url = url.rstrip("/")
        self.session = requests.Session()
        self.session.headers.update({"PRIVATE-TOKEN": token})

    def request(self, method: str, path: str, **kwargs):
        response = self.session.request(method, f"{self.url}/api/v4{path}", timeout=30, **kwargs)
        if response.status_code >= 400:
            raise RuntimeError(f"{method} {path} failed: {response.status_code} {response.text}")
        if response.text:
            return response.json()
        return None

    def find_user(self, username: str):
        users = self.request("GET", "/users", params={"username": username})
        return users[0] if users else None

    def ensure_group(self, path: str, name: str, parent_id: int | None = None):
        search = self.request("GET", "/groups", params={"search": path})
        for group in search:
            if group.get("path") == path and group.get("parent_id") == parent_id:
                return group

        payload = {
            "name": name,
            "path": path,
            "visibility": "private",
            "project_creation_level": "maintainer",
            "subgroup_creation_level": "owner",
        }
        if parent_id:
            payload["parent_id"] = parent_id
        return self.request("POST", "/groups", data=payload)

    def upsert_group_member(self, group_id: int, user_id: int, access_level: int) -> None:
        members = self.request("GET", f"/groups/{group_id}/members/all", params={"user_ids[]": user_id})
        if members:
            member = members[0]
            if member["access_level"] != access_level:
                self.request("PUT", f"/groups/{group_id}/members/{user_id}", data={"access_level": access_level})
            return
        self.request("POST", f"/groups/{group_id}/members", data={"user_id": user_id, "access_level": access_level})

    def protect_project_main(self, project_path: str) -> None:
        project_id = requests.utils.quote(project_path, safe="")
        protected = self.request("GET", f"/projects/{project_id}/protected_branches")
        if any(branch["name"] == "main" for branch in protected):
            return

        self.request(
            "POST",
            f"/projects/{project_id}/protected_branches",
            data={
                "name": "main",
                "push_access_level": GITLAB_ACCESS["maintainer"],
                "merge_access_level": GITLAB_ACCESS["maintainer"],
                "allow_force_push": "false",
            },
        )


def required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def ldap_connection() -> Connection:
    server = Server(required_env("LDAP_URI"), get_info=ALL)
    conn = Connection(
        server,
        user=required_env("LDAP_BIND_DN"),
        password=required_env("LDAP_BIND_PASSWORD"),
        auto_bind=True,
    )
    return conn


def ldap_group_members(conn: Connection, group_cn: str) -> Set[str]:
    group_base = required_env("LDAP_GROUP_BASE_DN")
    user_base = required_env("LDAP_USER_BASE_DN")
    conn.search(
        search_base=group_base,
        search_filter=f"(&(objectClass=groupOfNames)(cn={group_cn}))",
        search_scope=SUBTREE,
        attributes=["member", "memberUid"],
    )

    usernames: Set[str] = set()
    for entry in conn.entries:
        for member_dn in entry.member.values if "member" in entry else []:
            conn.search(
                search_base=member_dn,
                search_filter="(objectClass=*)",
                search_scope=SUBTREE,
                attributes=["uid"],
            )
            for user_entry in conn.entries:
                if "uid" in user_entry:
                    usernames.add(str(user_entry.uid.value))

        for member_uid in entry.memberUid.values if "memberUid" in entry else []:
            usernames.add(str(member_uid))

    if usernames:
        return usernames

    conn.search(
        search_base=user_base,
        search_filter=f"(&(objectClass=inetOrgPerson)(memberOf=cn={group_cn},{group_base}))",
        search_scope=SUBTREE,
        attributes=["uid"],
    )
    return {str(entry.uid.value) for entry in conn.entries if "uid" in entry}


def sync_access() -> None:
    gitlab = GitLabClient(required_env("GITLAB_URL"), required_env("GITLAB_TOKEN"))
    root_group_path = os.getenv("GITLAB_ROOT_GROUP", "horizon-relevance")
    project_paths = [p.strip() for p in os.getenv("GITLAB_PROJECT_PATHS", "").split(",") if p.strip()]

    root_group = gitlab.ensure_group(root_group_path, "Horizon Relevance")

    with ldap_connection() as conn:
        for mapping in GROUP_MAPPINGS:
            subgroup = gitlab.ensure_group(mapping.gitlab_group, mapping.gitlab_group.replace("-", " ").title(), root_group["id"])
            access_level = GITLAB_ACCESS[mapping.access]

            for username in sorted(ldap_group_members(conn, mapping.ldap_cn)):
                user = gitlab.find_user(username)
                if not user:
                    print(f"Skipping {username}: user has not logged into GitLab yet", file=sys.stderr)
                    continue
                gitlab.upsert_group_member(subgroup["id"], user["id"], access_level)
                print(f"Synced {username} -> {root_group_path}/{mapping.gitlab_group} as {mapping.access}")

    for project_path in project_paths:
        gitlab.protect_project_main(project_path)
        print(f"Protected main branch for {project_path}")


if __name__ == "__main__":
    sync_access()
