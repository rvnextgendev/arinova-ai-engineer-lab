"""In-memory GitHub Git-data and pull request fixture; never makes network calls."""
import copy
import hashlib
import json
from urllib.parse import unquote
from factory import governed_git as git


class FakeGitHub:
    def __init__(self, files=None, repository="example/calculator-four-ops-demo"):
        self.repository=repository
        self.private=True
        self.root="repos/"+repository
        self.calls=[]
        self.trees={}
        self.commits={}
        self.refs={}
        self.prs=[]
        self.fail_pr_once=False
        self.fail_pr_after_create=False
        self.base="a"*40
        tree=self.store_tree({p:("100644",git.blob_sha(t)) for p,t in (files or {"README.md":"# Seed\n"}).items()})
        self.commits[self.base]={"sha":self.base,"tree":{"sha":tree},"parents":[]}
        self.refs["main"]=self.base

    def store_tree(self, files):
        sha=hashlib.sha1(json.dumps(files,sort_keys=True).encode()).hexdigest()
        self.trees[sha]=copy.deepcopy(files)
        return sha

    def api(self, method, path, data=None):
        assert path.startswith(self.root)
        path=unquote(path[len(self.root):])
        self.calls.append((method,path,copy.deepcopy(data)))
        if method=="GET":
            if path=="":
                return {"full_name":self.repository,"private":self.private,"archived":False,"permissions":{"push":True}}
            if path.startswith("/git/ref/heads/"):
                branch=path.removeprefix("/git/ref/heads/")
                return {"ref":"refs/heads/"+branch,"object":{"sha":self.refs[branch]}}
            if path.startswith("/git/matching-refs/heads/"):
                prefix=path.removeprefix("/git/matching-refs/heads/")
                return [{"ref":"refs/heads/"+b,"object":{"sha":s}} for b,s in self.refs.items() if b.startswith(prefix)]
            if path.startswith("/git/commits/"):
                return copy.deepcopy(self.commits[path.rsplit("/",1)[1]])
            if path.startswith("/git/trees/"):
                sha=path.rsplit("/",1)[1].split("?")[0]
                return {"truncated":False,"tree":[{"path":p,"type":"blob","mode":m,"sha":s}
                                                   for p,(m,s) in self.trees[sha].items()]}
            if path.startswith("/pulls?"):
                from urllib.parse import parse_qs
                query=parse_qs(path.split("?",1)[1])
                head=query["head"][0].split(":",1)[1]
                base=query["base"][0]
                return [self.pr_view(p) for p in self.prs if p["head"]["ref"]==head and p["base"]["ref"]==base]
            if path.startswith("/pulls/"):
                return self.pr_view(self.prs[int(path.rsplit("/",1)[1])-1])
        elif method=="POST":
            if path=="/git/trees":
                tree=copy.deepcopy(self.trees[data["base_tree"]])
                for entry in data["tree"]:
                    assert entry["type"]=="blob"
                    tree[entry["path"]]=(entry["mode"],git.blob_sha(entry["content"]))
                return {"sha":self.store_tree(tree)}
            if path=="/git/commits":
                sha=hashlib.sha1(json.dumps(data,sort_keys=True).encode()).hexdigest()
                self.commits[sha]={"sha":sha,"tree":{"sha":data["tree"]},"parents":[{"sha":p} for p in data["parents"]]}
                return {"sha":sha}
            if path=="/git/refs":
                branch=data["ref"].removeprefix("refs/heads/")
                assert branch.startswith("factory/") and branch not in self.refs
                self.refs[branch]=data["sha"]
                return {"ref":data["ref"],"object":{"sha":data["sha"]}}
            if path=="/pulls":
                assert data["draft"] is True and data["head"].startswith("factory/")
                if self.fail_pr_once:
                    self.fail_pr_once=False
                    raise git.PublicationError("Fixture PR creation rejected")
                pr={"number":len(self.prs)+1,"state":"open","draft":True,"merged":False,
                    "head":{"ref":data["head"],"repo":{"full_name":self.repository}},
                    "base":{"ref":data["base"],"repo":{"full_name":self.repository}}}
                self.prs.append(pr)
                if self.fail_pr_after_create:
                    self.fail_pr_after_create=False
                    raise git.PublicationError("Fixture response lost after PR creation")
                return self.pr_view(pr)
        raise AssertionError((method,path,data))

    def pr_view(self, pr):
        pr=copy.deepcopy(pr)
        pr["head"]["sha"]=self.refs[pr["head"]["ref"]]
        pr["base"]["sha"]=self.refs[pr["base"]["ref"]]
        return pr

    def write_calls(self):
        return [(p,d) for m,p,d in self.calls if m!="GET"]
