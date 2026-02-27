import { DreamCreatorScene } from "./scene.js";
import { NodeManager } from "./nodes.js";
import { InteractionManager } from "./interactions.js";
import { ForceLayout } from "./ForceLayout.js";
import { DragController } from "./DragController.js";
import { ApiClient } from "./api.js";
import { getToken, setToken } from "./auth.js";

const sceneContainer = document.getElementById("scene-container");
const labelLayer = document.getElementById("label-layer");
const mobileCanvas = document.getElementById("mobile-canvas");
const statNodes = document.getElementById("stat-nodes");
const statEdges = document.getElementById("stat-edges");
const fpsMeter = document.getElementById("fps-meter");
const infoPanel = document.getElementById("info-panel");
const infoTitle = document.getElementById("info-title");
const infoAuthor = document.getElementById("info-author");
const infoDescription = document.getElementById("info-description");
const infoCategory = document.getElementById("info-category");
const infoScore = document.getElementById("info-score");
const infoTags = document.getElementById("info-tags");
const infoCreated = document.getElementById("info-created");
const scoreInnovation = document.getElementById("score-innovation");
const scoreFeasibility = document.getElementById("score-feasibility");
const scoreImpact = document.getElementById("score-impact");
const scoreRelevance = document.getElementById("score-relevance");
const scoreForesight = document.getElementById("score-foresight");
const infoClose = document.getElementById("info-close");
const addIdeaBtn = document.getElementById("add-idea-btn");
const modal = document.getElementById("idea-modal");
const modalClose = document.getElementById("modal-close");
const ideaForm = document.getElementById("idea-form");
const aiLoading = document.getElementById("ai-loading");
const toast = document.getElementById("toast");

const sessionTokenInput = document.getElementById("session-token");
const sessionSave = document.getElementById("session-save");

const api = new ApiClient();
const isMobile = window.matchMedia("(max-width: 768px)").matches;

let scene = null;
let nodeManager = null;
let interactionManager = null;
let dragController = null;
let forceLayout = null;
let localGraph = null;
let useLocalData = false;

let fpsFrames = 0;
let fpsLast = performance.now();

function showToast(message) {
  toast.textContent = message;
  toast.classList.remove("hidden");
  setTimeout(() => toast.classList.add("hidden"), 3000);
}

function toggleModal(visible) {
  if (visible) {
    modal.classList.remove("hidden");
  } else {
    modal.classList.add("hidden");
  }
}

function updateStats(stats) {
  statNodes.textContent = stats?.total_nodes ?? 0;
  statEdges.textContent = stats?.total_edges ?? 0;
}

function updateInfoPanel(data) {
  infoTitle.textContent = data.label || "Untitled";
  infoAuthor.textContent = `Publisher: ${data.author || "@unknown"}`;
  infoDescription.textContent = data.description || "";
  infoCategory.textContent = data.category || "--";
  if (data.score === 0 || data.score) {
    infoScore.textContent = Number(data.score).toFixed(1);
  } else {
    infoScore.textContent = "--";
  }
  infoTags.textContent = (data.tags || []).join(", ") || "--";
  infoCreated.textContent = data.created_at ? new Date(data.created_at).toLocaleDateString() : "--";

  const scores = data.ai_scores || {};
  scoreInnovation.textContent = scores.innovation ?? "--";
  scoreFeasibility.textContent = scores.feasibility ?? "--";
  scoreImpact.textContent = scores.impact ?? "--";
  scoreRelevance.textContent = scores.relevance ?? "--";
  scoreForesight.textContent = scores.foresight ?? "--";

  infoPanel.classList.add("show");
}

function updateFps() {
  if (!fpsMeter) {
    return;
  }
  fpsFrames += 1;
  const now = performance.now();
  if (now - fpsLast >= 500) {
    const fps = Math.round((fpsFrames * 1000) / (now - fpsLast));
    fpsMeter.textContent = fps.toString();
    fpsLast = now;
    fpsFrames = 0;
  }
}

function buildFallbackGraph() {
  const ideas = [
    {
      label: "AI-driven bridge integrity detection",
      description: "Computer vision pipeline to detect bridge cracks with 95% precision.",
      category: "academic",
      type: "blue",
      score: 92,
      tags: ["computer vision", "civil", "deep learning"],
      author: "@BridgeLab",
    },
    {
      label: "Quantum entanglement communication lattice",
      description: "Entanglement-based secure communication network for tamper-proof transfer.",
      category: "academic",
      type: "blue",
      score: 88,
      tags: ["quantum", "communication", "cryptography"],
      author: "@QLab",
    },
    {
      label: "Carbon nanotube supercapacitor grid",
      description: "Graphene nanotube composite boosts energy density 3x with minute recharge.",
      category: "engineering",
      type: "green",
      score: 85,
      tags: ["materials", "energy storage", "nanotech"],
      author: "@NanoForge",
    },
    {
      label: "City air quality forecasting mesh",
      description: "Forecasts pollution 48 hours ahead by fusing meteo and traffic data.",
      category: "engineering",
      type: "green",
      score: 79,
      tags: ["environment", "prediction", "smart city"],
      author: "@Atmos",
    },
    {
      label: "Neural interface rehabilitation exosuit",
      description: "Brain-signal driven exosuit to restore mobility for stroke recovery.",
      category: "interdisciplinary",
      type: "purple",
      score: 91,
      tags: ["BCI", "rehab", "neuroscience"],
      author: "@NeuroMed",
    },
    {
      label: "Blockchain carbon trading ledger",
      description: "Decentralized carbon trading platform with transparent audit trails.",
      category: "interdisciplinary",
      type: "purple",
      score: 76,
      tags: ["blockchain", "climate", "policy"],
      author: "@CarbonLoop",
    },
    {
      label: "AI-assisted education equity engine",
      description: "Personalized learning planner to narrow urban-rural education gaps.",
      category: "social",
      type: "orange",
      score: 83,
      tags: ["edtech", "equity", "AI"],
      author: "@EquityLab",
    },
    {
      label: "Autonomous driving ethics protocol",
      description: "Multi-cultural ethical framework for autonomous vehicle edge cases.",
      category: "social",
      type: "orange",
      score: 72,
      tags: ["ethics", "autonomy", "safety"],
      author: "@EthicsNet",
    },
  ];

  const nodes = ideas.map((idea, index) => ({
    id: `seed-${index + 1}`,
    label: idea.label,
    description: idea.description,
    type: idea.type,
    category: idea.category,
    position: null,
    score: idea.score,
    author: idea.author,
    created_at: new Date().toISOString(),
    tags: idea.tags,
    ai_scores: {
      innovation: Math.round(idea.score * 0.9),
      feasibility: Math.round(idea.score * 0.85),
      impact: Math.round(idea.score * 0.95),
      relevance: Math.round(idea.score * 0.9),
      foresight: Math.round(idea.score * 0.88),
    },
  }));

  const edges = [];
  for (let i = 0; i < nodes.length; i += 1) {
    for (let j = i + 1; j < Math.min(i + 3, nodes.length); j += 1) {
      edges.push({ from: nodes[i].id, to: nodes[j].id, strength: 0.45 });
    }
  }

  return {
    nodes,
    edges,
    stats: {
      total_nodes: nodes.length,
      total_edges: edges.length,
    },
  };
}

function ensureGraphData(graphData) {
  if (graphData?.nodes?.length) {
    useLocalData = false;
    return graphData;
  }
  if (!localGraph) {
    localGraph = buildFallbackGraph();
  }
  useLocalData = true;
  return localGraph;
}

function render2DGraph(graphData) {
  const ctx = mobileCanvas.getContext("2d");
  const { width, height } = mobileCanvas.getBoundingClientRect();
  mobileCanvas.width = width * window.devicePixelRatio;
  mobileCanvas.height = height * window.devicePixelRatio;
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.scale(window.devicePixelRatio, window.devicePixelRatio);

  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = "rgba(255,255,255,0.6)";

  const nodes = graphData.nodes || [];
  const edges = graphData.edges || [];
  if (!nodes.length) {
    return;
  }

  const xs = nodes.map((n) => n.position?.x ?? 0);
  const ys = nodes.map((n) => n.position?.y ?? 0);
  const minX = Math.min(...xs);
  const maxX = Math.max(...xs);
  const minY = Math.min(...ys);
  const maxY = Math.max(...ys);

  const scaleX = (width - 80) / (maxX - minX || 1);
  const scaleY = (height - 80) / (maxY - minY || 1);

  const project = (node) => {
    const x = ((node.position?.x ?? 0) - minX) * scaleX + 40;
    const y = ((node.position?.y ?? 0) - minY) * scaleY + 40;
    return { x, y };
  };

  ctx.strokeStyle = "rgba(255,255,255,0.1)";
  edges.forEach((edge) => {
    const fromNode = nodes.find((n) => n.id === edge.from);
    const toNode = nodes.find((n) => n.id === edge.to);
    if (!fromNode || !toNode) {
      return;
    }
    const from = project(fromNode);
    const to = project(toNode);
    ctx.beginPath();
    ctx.moveTo(from.x, from.y);
    ctx.lineTo(to.x, to.y);
    ctx.stroke();
  });

  nodes.forEach((node) => {
    const { x, y } = project(node);
    ctx.fillStyle = node.type === "green"
      ? "#00ff88"
      : node.type === "purple"
      ? "#aa00ff"
      : node.type === "orange"
      ? "#ff8800"
      : "#00aaff";
    ctx.beginPath();
    ctx.arc(x, y, 5, 0, Math.PI * 2);
    ctx.fill();
  });
}

async function refreshGraph() {
  let graphData = null;
  try {
    graphData = await api.getGraph();
  } catch (error) {
    graphData = null;
  }
  graphData = ensureGraphData(graphData);
  updateStats(graphData.stats);
  if (isMobile) {
    render2DGraph(graphData);
    return;
  }

  nodeManager.clear();
  nodeManager.createNodes(graphData.nodes || []);
  nodeManager.createConnections(graphData.edges || []);
  if (forceLayout) {
    forceLayout.sync(nodeManager.nodes);
  }
  if (dragController) {
    dragController.setNodes(nodeManager.nodes);
  }
}

async function init() {
  sessionTokenInput.value = getToken();
  sessionSave.addEventListener("click", () => {
    setToken(sessionTokenInput.value.trim());
    showToast("Session updated");
  });

  addIdeaBtn.addEventListener("click", () => toggleModal(true));
  modalClose.addEventListener("click", () => toggleModal(false));
  infoClose.addEventListener("click", () => infoPanel.classList.remove("show"));

  ideaForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    aiLoading.classList.remove("hidden");

    const formData = new FormData(ideaForm);
    const tagsRaw = (formData.get("tags") || "").toString();
    const tags = tagsRaw
      .split(",")
      .map((tag) => tag.trim())
      .filter(Boolean)
      .slice(0, 5);

    const payload = {
      title: formData.get("title"),
      description: formData.get("description"),
      category: formData.get("category"),
      tags,
    };

    try {
      const result = await api.submitIdea(payload);
      showToast(result.message || "Submitted");
      await refreshGraph();
      ideaForm.reset();
      toggleModal(false);
    } catch (error) {
      if (!localGraph) {
        localGraph = buildFallbackGraph();
      }
      const id = `local-${Date.now()}`;
      const fallbackNode = {
        id,
        label: payload.title || "Untitled",
        description: payload.description || "",
        category: payload.category || "Other",
        type: "purple",
        position: null,
        score: 70,
        author: "@local",
        created_at: new Date().toISOString(),
        tags,
        ai_scores: {
          innovation: 70,
          feasibility: 68,
          impact: 72,
          relevance: 65,
          foresight: 69,
        },
      };
      localGraph.nodes.push(fallbackNode);
      if (localGraph.nodes.length > 1) {
        const target = localGraph.nodes[Math.floor(Math.random() * (localGraph.nodes.length - 1))];
        localGraph.edges.push({ from: fallbackNode.id, to: target.id, strength: 0.4 });
      }
      localGraph.stats.total_nodes = localGraph.nodes.length;
      localGraph.stats.total_edges = localGraph.edges.length;
      useLocalData = true;
      showToast("API unavailable, added locally.");
      await refreshGraph();
      ideaForm.reset();
      toggleModal(false);
    } finally {
      aiLoading.classList.add("hidden");
    }
  });

  const chips = document.querySelectorAll(".chip");
  chips.forEach((chip) => {
    chip.addEventListener("click", () => {
      chips.forEach((btn) => btn.classList.remove("active"));
      chip.classList.add("active");
      if (nodeManager) {
        nodeManager.setFilter(chip.dataset.filter || "all");
      }
    });
  });

  let graphData = null;
  try {
    graphData = await api.getGraph();
  } catch (error) {
    showToast("Graph unavailable, loading fallback");
    graphData = null;
  }

  graphData = ensureGraphData(graphData);
  updateStats(graphData.stats);

  if (isMobile) {
    render2DGraph(graphData);
    return;
  }

  scene = new DreamCreatorScene(sceneContainer);
  nodeManager = new NodeManager(scene.scene, scene.camera, labelLayer);
  nodeManager.createNodes(graphData.nodes || []);
  nodeManager.createConnections(graphData.edges || []);
  forceLayout = new ForceLayout({
    centerForce: 0.05,
    repelForce: 100,
    damping: 0.9,
    categoryForce: 0.04,
  });
  forceLayout.sync(nodeManager.nodes);

  interactionManager = new InteractionManager(scene, nodeManager, updateInfoPanel);
  interactionManager.nodeManager = nodeManager;

  dragController = new DragController(scene, nodeManager, {
    onDragStateChange: (state) => interactionManager.setDragging(state),
  });

  scene.setAnimationHook((delta) => {
    forceLayout.update(nodeManager.nodes, delta);
    nodeManager.updateConnections();
    nodeManager.animateConnections();
    nodeManager.updateBillboards();
    nodeManager.updateLabels();
    updateFps();
  });
}

init();
