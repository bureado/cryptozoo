FROM registry.fedoraproject.org/fedora:latest
RUN dnf -y install python3 openssl gnupg2 rpm-build rpm-sign createrepo_c && dnf clean all
WORKDIR /opt/cryptozoo
COPY zoo.py fixtures.py mirror.py ./
COPY scenarios/dnf-https/ scenarios/dnf-https/
ENTRYPOINT ["python3", "zoo.py", "run", "dnf-https"]
