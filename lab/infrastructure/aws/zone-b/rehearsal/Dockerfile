FROM python:3.14-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/* && useradd --create-home rehearsal
USER rehearsal
WORKDIR /home/rehearsal
COPY --chown=rehearsal requirements.txt requirements.yml ./
RUN python -m pip install --user --no-cache-dir -r requirements.txt pywinrm==0.5.0 && /home/rehearsal/.local/bin/ansible-galaxy collection install --no-deps -r requirements.yml
ENV PATH=/home/rehearsal/.local/bin:$PATH ANSIBLE_HOST_KEY_CHECKING=false
