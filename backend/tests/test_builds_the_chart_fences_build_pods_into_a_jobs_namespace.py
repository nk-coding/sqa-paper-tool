"""Guards for ADR 4 "The fence" in the Helm chart, read from the templates (CI renders them with
helm in scripts/check-chart.sh, which asserts the rendered objects; this guard runs without helm).
In mode k8s the chart puts build pods into ``<release>-jobs``: a Namespace labelled Pod Security
``restricted``, a default-deny NetworkPolicy and the build-pod policy (egress only to the compiler's
8061 in the release namespace, no DNS: pods call back by the compiler pod's IP) live there, and so do
the compiler's only Role and RoleBinding. A ValidatingAdmissionPolicy with a Deny binding pins what the
compiler's ServiceAccount may create: the jobs namespace, the build image, emptyDir volumes only, no
envFrom/valueFrom, no token, no host namespaces or ports, the restricted securityContext, the labels."""

from __future__ import annotations

import re
from pathlib import Path

CHART = Path(__file__).resolve().parents[2] / "infra" / "helm" / "sqa-paper-tool"
K8S = (CHART / "templates" / "compiler-k8s.yaml").read_text()


def _documents() -> dict[str, str]:
    """kind -> the template text of each object (several of a kind joined)."""
    found: dict[str, str] = {}
    for doc in K8S.split("\n---\n"):
        kind = re.search(r"^kind: (\w+)$", doc, re.M)
        if kind:
            found[kind.group(1)] = found.get(kind.group(1), "") + doc
    return found


def test_the_compilers_only_pod_rights_are_in_the_jobs_namespace():
    docs = _documents()
    assert K8S.count("\nkind: Role\n") == 1 and K8S.count("\nkind: RoleBinding\n") == 1
    assert "kind: ClusterRole" not in K8S
    for kind in ("Role", "RoleBinding"):
        assert "  namespace: {{ $jobs }}\n" in docs[kind], kind
    assert "    namespace: {{ .Release.Namespace }}" in docs["RoleBinding"]  # the subject
    assert 'printf "%s-jobs" .Release.Name' in (CHART / "templates" / "_helpers.tpl").read_text()
    assert "{{- if eq $jobs .Release.Namespace }}" in K8S


def test_the_jobs_namespace_enforces_restricted_and_denies_all_traffic_by_default():
    docs = _documents()
    for mode in ("enforce", "audit", "warn"):
        assert f"pod-security.kubernetes.io/{mode}: restricted" in docs["Namespace"]
    policies = docs["NetworkPolicy"]
    assert policies.count("  namespace: {{ $jobs }}\n") == 2
    assert "  podSelector: {}\n  policyTypes: [Ingress, Egress]" in policies   # the default deny
    build = policies[policies.index("-compiler-build"):]
    assert "ingress: []" in build and "port: 8061" in build
    assert "kubernetes.io/metadata.name: {{ .Release.Namespace }}" in build
    assert "53" not in build and "ipBlock" not in build                       # no DNS, no addresses


def test_the_admission_policy_pins_the_service_account_to_the_build_pod_shape():
    docs = _documents()
    policy, binding = docs["ValidatingAdmissionPolicy"], docs["ValidatingAdmissionPolicyBinding"]
    assert "failurePolicy: Fail" in policy and "validationActions: [Deny]" in binding
    assert "request.userInfo.username == 'system:serviceaccount:%s:%s'" in policy
    for rule in ("request.namespace == '%s'", "c.image == '%s'",
                 "object.spec.volumes.all(v, has(v.emptyDir))",
                 "!has(c.envFrom)", "!has(e.valueFrom)", "object.spec.automountServiceAccountToken == false",
                 "object.spec.hostNetwork", "object.spec.hostPID", "object.spec.hostIPC", "!has(p.hostPort)",
                 "seccompProfile.type == 'RuntimeDefault'", "'ALL' in c.securityContext.capabilities.drop",
                 "c.securityContext.allowPrivilegeEscalation == false", "!has(object.spec.initContainers)",
                 "labels['app.kubernetes.io/component'] == 'compiler-build'"):
        assert rule in policy, rule
    assert '$image := include "papers.buildImage" .' in K8S


def test_the_compiler_takes_callbacks_from_the_jobs_namespace_only():
    compiler = (CHART / "templates" / "compiler.yaml").read_text()
    callback = compiler[compiler.index("{{- if $k8s }}\n    # Build pods"):]
    ingress = callback.split("egress:")[0]
    assert 'kubernetes.io/metadata.name: {{ include "papers.jobsNamespace" . }}' in ingress
    helpers = (CHART / "templates" / "_helpers.tpl").read_text()
    assert "- name: COMPILER_K8S_JOBS_NAMESPACE" in helpers
