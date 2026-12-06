import re
from typing import Optional

from info_model import InfoModel

# name, tag, url, namespace

def inline_oci_repository_name(walk) -> str:
  # helm-controller names the OCIRepository it generates for an inline
  # `spec.chart.kind: OCIRepository` source <namespace>-<name>
  release_name = walk('metadata.name')
  namespace = walk('metadata.namespace')
  return f"{namespace}-{release_name}" if namespace else release_name

class FluxOCIRepository(InfoModel):
  name: str
  tag: str
  url: str
  namespace: Optional[str]
  repo_name: str

class FluxOCIRepositoryScanner:
  api_version = "source.toolkit.fluxcd.io"
  kind = "OCIRepository"
  helm_release_api_version = "helm.toolkit.fluxcd.io"
  def pre_check(self, stream) -> bool:
    try:
      contains_api_version = False
      contains_kind = False
      for line in stream:
        if line.strip().startswith("apiVersion: " + self.api_version) or \
          line.strip().startswith("apiVersion: " + self.helm_release_api_version):
          contains_api_version = True
        # also matches the indented `kind: OCIRepository` of an inline HelmRelease chart source
        if line.strip() == "kind: " + self.kind:
          contains_kind = True
        if contains_api_version and contains_kind:
          return True
    except UnicodeDecodeError as e:
      print("unicode error", e) 
    return False

  def check(self, walk) -> bool:
    return (self._oci_repository(walk) or self._inline_helm_release_source(walk)) and \
      walk('metadata.name', lambda x: re.match(r'^[^{}]+$', x) is not None)

  def _oci_repository(self, walk):
    return walk('apiVersion', lambda x: x.startswith(self.api_version)) and \
      walk('kind', lambda x: x == self.kind)

  # HelmRelease with `spec.chart.kind: OCIRepository` (Flux 2.10+): the source is defined inline
  # under spec.chart.spec and helm-controller creates the OCIRepository from it
  def _inline_helm_release_source(self, walk):
    return walk('apiVersion', lambda x: x.startswith(self.helm_release_api_version)) and \
      walk('kind', lambda x: x == "HelmRelease") and \
      walk('spec.chart.kind', lambda x: x == self.kind) and \
      walk('spec.chart.spec.url', lambda x: x is not None)

  def parse(self, walk, rest: InfoModel) -> FluxOCIRepository:
    if self._inline_helm_release_source(walk):
      name = inline_oci_repository_name(walk)
      tag = walk('spec.chart.spec.ref.tag')
      url = walk('spec.chart.spec.url')
    else:
      name = walk('metadata.name')
      tag = walk('spec.ref.tag')
      url = walk('spec.url')
    namespace = walk('metadata.namespace')

    return FluxOCIRepository.parse_obj(rest.dict() | {
      'name': name,
      'tag': tag,
      'url': url,
      'namespace': namespace,
      'repo_name': rest.repo_name,
    })

  def create_table(self, c1, c2):
    c1.execute('''DROP TABLE IF EXISTS flux_oci_repository''')
    c1.execute('''CREATE TABLE IF NOT EXISTS flux_oci_repository
                  (name text NOT NULL, 
                  tag text NOT NULL, 
                  url text NOT NULL,
                  namespace text NULL,
                  repo_name text NOT NULL)''')

  def insert(self, c1, c2, data: FluxOCIRepository):
    c1.execute(
      "INSERT INTO flux_oci_repository VALUES (?, ?, ?, ?, ?)",
      (
        data.name, 
        data.tag, 
        data.url,
        data.namespace,
        data.repo_name,
      ))
  
  def test(self, c1, c2) -> bool:
    c1.execute("SELECT count(*) FROM flux_oci_repository")
    c = c1.fetchone()[0]
    print("flux_oci_repository count", c)
    return c > 100
