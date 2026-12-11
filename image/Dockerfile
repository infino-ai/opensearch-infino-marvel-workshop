# OpenSearch + the Infino plugin, ready for the Marvel workshop:
# the MiniLM model and PyTorch's native libraries are inside the image, so
# nothing is downloaded on the day, and security is off for a local laptop.
#
# Build on top of an opensearch-infino image of the same architecture:
#   docker build -t opensearch-infino-marvel-workshop --build-arg BASE=opensearch-infino:3.9.0 image/
# model/ and djl/<arch>/ are not in git; see the README's "Building the image".
ARG BASE=opensearch-infino:3.9.0
FROM ${BASE}
ARG TARGETARCH
# The legacy builder leaves TARGETARCH empty; pass --build-arg ARCH=amd64 (or arm64) there.
ARG ARCH=${TARGETARCH}

# PyTorch libraries where ml-commons looks for them. On first start Docker copies
# this folder into the empty data volume, so the model deploys without internet.
COPY --chown=1000:1000 djl/${ARCH}/ /usr/share/opensearch/data/ml_cache/pytorch/
COPY --chown=1000:1000 model/sentence-transformers_all-MiniLM-L6-v2-1.0.2-torch_script.zip /usr/share/opensearch/workshop/model/
COPY --chown=1000:1000 register.json marvel-embed.json ask-connector.json agent-semantic.json agent-hybrid.json /usr/share/opensearch/workshop/
COPY --chown=1000:1000 setup.sh workshop-entrypoint.sh /usr/share/opensearch/workshop/

# Some builders create ml_cache itself as root; OpenSearch must write into it.
# Not recursive: the files inside already belong to opensearch, and a recursive
# chown would copy all 400 MB into a new layer.
USER root
RUN chown 1000:1000 /usr/share/opensearch/data/ml_cache \
 && chmod 755 /usr/share/opensearch/workshop/setup.sh /usr/share/opensearch/workshop/workshop-entrypoint.sh
USER 1000

# A single local node without passwords or TLS: plain http://localhost:9200.
ENV discovery.type=single-node \
    DISABLE_SECURITY_PLUGIN=true \
    DISABLE_INSTALL_DEMO_CONFIG=true \
    DISABLE_PERFORMANCE_ANALYZER_AGENT_CLI=true

LABEL org.opencontainers.image.title="opensearch-infino-marvel-workshop" \
      org.opencontainers.image.description="OpenSearch with the Infino plugin and a MiniLM model, for the Marvel search workshop"

ENTRYPOINT ["/usr/share/opensearch/workshop/workshop-entrypoint.sh"]
CMD ["opensearch"]
