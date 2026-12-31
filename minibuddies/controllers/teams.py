"""캐릭터 팀 · 즐겨찾기 (기획안 4탄 ③).

cfg.teams = [{"name": "공부할 때", "chars": ["frieren", "fern"]}], cfg.team_fav = ["lize", ...]
팀을 고르면 바로 그 친구들로 바뀌고 되돌리기 알림(3탄). 이 PC 에 없는 친구는 빼고 부름.
"""


class TeamsController:
    def teams_list(self):
        t = self.cfg.get("teams")
        return [x for x in t if isinstance(x, dict) and x.get("name") and x.get("chars")] if isinstance(t, list) else []

    def team_save(self, name, chars):
        name = str(name).strip()[:20] or "새 팀"
        chars = [c for c in chars if c in self.roster]
        if not chars:
            return None
        teams = [t for t in self.teams_list() if t["name"] != name]
        teams.append({"name": name, "chars": chars})
        self.cfg["teams"] = teams[-12:]
        self.save_cfg()
        self.ask_log(f"team: save {name} {chars}")
        return name

    def team_rename(self, old, new):
        new = str(new).strip()[:20]
        if not new:
            return
        for t in self.teams_list():
            if t["name"] == old:
                t["name"] = new
        self.save_cfg()

    def team_delete(self, name):
        self.cfg["teams"] = [t for t in self.teams_list() if t["name"] != name]
        self.save_cfg()

    def team_now(self):
        """지금 화면 친구들과 똑같은 팀 이름 (없으면 None)"""
        cur = set(self.team)
        return next((t["name"] for t in self.teams_list() if set(t["chars"]) == cur), None)

    def team_apply(self, name):
        t = next((x for x in self.teams_list() if x["name"] == name), None)
        if t is None:
            return False
        want = [c for c in t["chars"] if c in self.roster]
        miss = [c for c in t["chars"] if c not in self.roster]
        if not want:
            return False
        old = list(self.team)
        if set(want) != set(old):
            self.set_team(want)
            msg = f"'{name}' 팀으로 바꿨어요"
            if miss:
                msg += f" ({len(miss)}명은 이 PC 에 없어서 뺐어요)"
            self.undo_toast(msg, lambda: self.set_team(old))
            self.ask_log(f"team: apply {name}")
        return True

    def fav_list(self):
        f = self.cfg.get("team_fav")
        return list(f) if isinstance(f, list) else []

    def fav_toggle(self, c):
        f = self.fav_list()
        f = [x for x in f if x != c] if c in f else f + [c]
        self.cfg["team_fav"] = f
        self.save_cfg()
        return c in f
