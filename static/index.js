class StringArtGenerator {
    constructor() {
        this.PINS = 240;
        this.sequence = [];
        this.currentStep = 0;
        this.isAnimating = false;
        this.animationSpeed = 100;
        this.pinCoords = [];
        
        this.originalCanvas = document.getElementById('originalCanvas');
        this.stringCanvas = document.getElementById('stringCanvas');
        this.originalCtx = this.originalCanvas.getContext('2d');
        this.stringCtx = this.stringCanvas.getContext('2d');
        
        this.setupEventListeners();
        this.calculatePinCoords();
        this.initializeCanvas();
    }

    setupEventListeners() {
        document.getElementById('imageForm').addEventListener('submit', (e) => this.processImage(e));
        document.getElementById('templateForm').addEventListener('submit', (e) => this.generateTemplate(e));
        document.getElementById('startBtn').addEventListener('click', () => this.startAnimation());
        document.getElementById('pauseBtn').addEventListener('click', () => this.pauseAnimation());
        document.getElementById('nextBtn').addEventListener('click', () => this.nextStep());
        document.getElementById('prevBtn').addEventListener('click', () => this.previousStep());
        document.getElementById('resetBtn').addEventListener('click', () => this.reset());
        document.getElementById('speedSlider').addEventListener('input', (e) => this.updateSpeed(e));
        
        // Space key for next step
        document.addEventListener('keydown', (e) => {
            if (e.code === 'Space' && !e.target.matches('input, textarea')) {
                e.preventDefault();
                this.nextStep();
            }
        });
    }

    async processImage(event) {
        event.preventDefault();
        
        const formData = new FormData(event.target);
        
        document.getElementById('loading').style.display = 'block';
        this.showAlert('Procesando imagen...', 'info');
        
        try {
            const response = await fetch('/process_image', {
                method: 'POST',
                body: formData
            });
            
            const result = await response.json();
            
            if (result.success) {
                this.sequence = result.sequence;
                this.PINS = parseInt(document.getElementById('pins').value);
                
                // Show original image
                const img = new Image();
                img.onload = () => {
                    const canvasWidth = this.originalCanvas.width;
                    const canvasHeight = this.originalCanvas.height;

                    const imgRatio = img.width / img.height;
                    const canvasRatio = canvasWidth / canvasHeight;

                    let drawWidth, drawHeight, offsetX, offsetY;

                    if (imgRatio > canvasRatio) {
                        // Imagen más ancha → ajustamos al ancho
                        drawWidth = canvasWidth;
                        drawHeight = canvasWidth / imgRatio;
                        offsetX = 0;
                        offsetY = (canvasHeight - drawHeight) / 2;
                    } else {
                        // Imagen más alta → ajustamos a la altura
                        drawHeight = canvasHeight;
                        drawWidth = canvasHeight * imgRatio;
                        offsetX = (canvasWidth - drawWidth) / 2;
                        offsetY = 0;
                    }

                    this.originalCtx.clearRect(0, 0, canvasWidth, canvasHeight);
                    this.originalCtx.drawImage(img, offsetX, offsetY, drawWidth, drawHeight);
                };
                img.src = result.image_preview;
                
                // Update sequence textarea
                document.getElementById('sequenceInput').value = result.sequence.join(',');
                
                // Enable controls
                this.calculatePinCoords();
                this.reset();
                this.enableControls();
                
                this.showAlert(`Secuencia generada exitosamente! ${result.total_lines} líneas.`, 'success');
            } else {
                this.showAlert(`Error: ${result.error}`, 'error');
            }
        } catch (error) {
            this.showAlert(`Error de conexión: ${error.message}`, 'error');
        } finally {
            document.getElementById('loading').style.display = 'none';
        }
    }

    // Reemplaza la función generateTemplate existente con esta versión:

async generateTemplate(event) {
    event.preventDefault();
    
    const formData = new FormData(event.target);
    
    this.showAlert('Generando plantilla...', 'info');
    
    try {
        const response = await fetch('/generate_template', {
            method: 'POST',
            body: formData
        });
        
        const result = await response.json();
        
        if (result.success) {
            // Mostrar la plantilla en el modal centrado
            this.showTemplatePreview(result);
            this.showAlert('Plantilla generada exitosamente!', 'success');
        } else {
            this.showAlert(`Error: ${result.error}`, 'error');
        }
    } catch (error) {
        this.showAlert(`Error de conexión: ${error.message}`, 'error');
    }
}

// Agregar estas nuevas funciones a la clase StringArtGenerator:

showTemplatePreview(result) {
    const container = document.getElementById('templatePreviewContainer');
    const imageContainer = document.getElementById('templateImageContainer');
    const actionsContainer = document.getElementById('templateActions');
    
    // Limpiar contenido anterior
    imageContainer.innerHTML = '';
    actionsContainer.innerHTML = '';
    
    // Crear imagen de preview
    if (result.template_preview) {
        const previewImg = document.createElement('img');
        previewImg.src = result.template_preview;
        previewImg.alt = 'Preview de la plantilla';
        imageContainer.appendChild(previewImg);
    }
    
    // Crear botón de descarga
    const downloadLink = document.createElement('a');
    downloadLink.href = result.download_url;
    downloadLink.download = result.filename;
    downloadLink.textContent = `📥 Descargar ${result.filename}`;
    downloadLink.className = 'btn btn-success';
    
    // Crear botón para cerrar
    const closeBtn = document.createElement('button');
    closeBtn.textContent = '❌ Cerrar';
    closeBtn.className = 'btn btn-secondary';
    closeBtn.onclick = () => this.hideTemplatePreview();
    
    actionsContainer.appendChild(downloadLink);
    actionsContainer.appendChild(closeBtn);
    
    // Mostrar el modal
    container.style.display = 'flex';
    
    // Configurar el botón de cerrar del modal
    document.getElementById('templateCloseBtn').onclick = () => this.hideTemplatePreview();
    
    // Cerrar con ESC
    document.addEventListener('keydown', this.handleEscKey.bind(this));
    
    // Cerrar al hacer clic fuera del contenido
    container.onclick = (e) => {
        if (e.target === container) {
            this.hideTemplatePreview();
        }
    };
}

hideTemplatePreview() {
    const container = document.getElementById('templatePreviewContainer');
    container.style.display = 'none';
    document.removeEventListener('keydown', this.handleEscKey.bind(this));
}

handleEscKey(event) {
    if (event.key === 'Escape') {
        this.hideTemplatePreview();
    }
}

    calculatePinCoords() {
        const centerX = this.stringCanvas.width / 2;
        const centerY = this.stringCanvas.height / 2;
        const radius = Math.min(this.stringCanvas.width, this.stringCanvas.height) / 2 - 30;
        
        this.pinCoords = [];
        for (let i = 0; i < this.PINS; i++) {
            const angle = (2 * Math.PI * i) / this.PINS;
            const x = centerX + radius * Math.cos(angle);
            const y = centerY + radius * Math.sin(angle);
            this.pinCoords.push({ x, y });
        }
    }

    initializeCanvas() {
        // String canvas - white background
        this.stringCtx.fillStyle = '#ffffff';
        this.stringCtx.fillRect(0, 0, this.stringCanvas.width, this.stringCanvas.height);
        this.drawPins();
    }

    drawPins() {
        this.stringCtx.fillStyle = '#cccccc';
        this.pinCoords.forEach((pin, index) => {
            this.stringCtx.beginPath();
            this.stringCtx.arc(pin.x, pin.y, 2, 0, 2 * Math.PI);
            this.stringCtx.fill();
            
            // Show pin numbers every 20 pins
            if (index % 30 === 0) {
                this.stringCtx.fillStyle = '#888888';
                this.stringCtx.font = '10px Arial';
                this.stringCtx.textAlign = 'center';
                this.stringCtx.fillText(index.toString(), pin.x, pin.y - 8);
                this.stringCtx.fillStyle = '#cccccc';
            }
        });
    }

    startAnimation() {
        if (this.sequence.length === 0) {
            this.showAlert('Por favor, procesa una imagen primero.', 'error');
            return;
        }
        
        this.isAnimating = true;
        document.getElementById('startBtn').disabled = true;
        document.getElementById('pauseBtn').disabled = false;
        
        this.animationLoop();
    }

    pauseAnimation() {
        this.isAnimating = false;
        document.getElementById('startBtn').disabled = false;
        document.getElementById('pauseBtn').disabled = true;
    }

    animationLoop() {
        if (!this.isAnimating || this.currentStep >= this.sequence.length - 1) {
            this.pauseAnimation();
            return;
        }
        
        this.nextStep();
        setTimeout(() => this.animationLoop(), this.animationSpeed);
    }

    nextStep() {
        if (this.currentStep >= this.sequence.length - 1) return;
        
        const fromPin = this.sequence[this.currentStep];
        const toPin = this.sequence[this.currentStep + 1];
        
        this.drawLine(fromPin, toPin);
        this.currentStep++;
        
        this.updateStepDisplay(fromPin, toPin);
        this.updateProgressInfo();
    }

    previousStep() {
        if (this.currentStep <= 0) return;
        
        // Reinitialize canvas and redraw up to previous step
        this.initializeCanvas();
        let targetStep = this.currentStep - 1;
        
        for (let i = 0; i < targetStep; i++) {
            const fromPin = this.sequence[i];
            const toPin = this.sequence[i + 1];
            this.drawLine(fromPin, toPin);
        }
        
        this.currentStep = targetStep;
        
        const fromPin = this.sequence[this.currentStep - 1] ?? 0;
        const toPin = this.sequence[this.currentStep];
        this.updateStepDisplay(fromPin, toPin);
        this.updateProgressInfo();
    }

    drawLine(fromPin, toPin) {
        if (fromPin >= this.pinCoords.length || toPin >= this.pinCoords.length) return;
        
        const fromCoord = this.pinCoords[fromPin];
        const toCoord = this.pinCoords[toPin];
        
        this.stringCtx.strokeStyle = '#000000';
        this.stringCtx.lineWidth = 0.6;
        this.stringCtx.globalAlpha = 0.3;
        
        this.stringCtx.beginPath();
        this.stringCtx.moveTo(fromCoord.x, fromCoord.y);
        this.stringCtx.lineTo(toCoord.x, toCoord.y);
        this.stringCtx.stroke();
        
        this.stringCtx.globalAlpha = 1.0;
    }

    updateStepDisplay(fromPin, toPin) {
        document.getElementById('stepDisplay').textContent = `Pin ${fromPin} → Pin ${toPin}`;
    }

    updateProgressInfo() {
        const total = this.sequence.length - 1;
        document.getElementById('progressInfo').textContent = `Línea: ${this.currentStep} / ${total}`;
    }

    updateSpeed(event) {
        this.animationSpeed = parseInt(event.target.value);
        document.getElementById('speedDisplay').textContent = `${this.animationSpeed}ms`;
    }

    reset() {
        this.pauseAnimation();
        this.currentStep = 0;
        this.initializeCanvas();
        this.updateStepDisplay(0, 0);
        this.updateProgressInfo();
    }

    enableControls() {
        document.getElementById('startBtn').disabled = false;
        document.getElementById('nextBtn').disabled = false;
        document.getElementById('prevBtn').disabled = false;
        document.getElementById('resetBtn').disabled = false;
    }

    showAlert(message, type) {
        const alertsContainer = document.getElementById('alerts');
        const alert = document.createElement('div');
        alert.className = `alert alert-${type === 'error' ? 'error' : 'success'}`;
        alert.textContent = message;
        
        alertsContainer.innerHTML = '';
        alertsContainer.appendChild(alert);
        
        // Auto remove after 5 seconds
        setTimeout(() => {
            if (alert.parentElement) {
                alert.remove();
            }
        }, 5000);
    }
}

// Initialize the application when page loads
document.addEventListener('DOMContentLoaded', () => {
    new StringArtGenerator();
 
    (function(){
        const helpBtn = document.getElementById('minDistanceHelpBtn');
        const tooltip = document.getElementById('minDistanceHelp');

        if(!helpBtn || !tooltip) return;

        function showTooltip() {
            tooltip.hidden = false;
            tooltip.setAttribute('data-visible', 'true');
            helpBtn.setAttribute('aria-expanded', 'true');
        }
        function hideTooltip() {
            tooltip.hidden = true;
            tooltip.removeAttribute('data-visible');
            helpBtn.setAttribute('aria-expanded', 'false');
        }

        // mouse & keyboard
        helpBtn.addEventListener('mouseenter', showTooltip);
        helpBtn.addEventListener('mouseleave', hideTooltip);
        helpBtn.addEventListener('focus', showTooltip);
        helpBtn.addEventListener('blur', hideTooltip);

        // click / tap toggles (útil en móvil)
        helpBtn.addEventListener('click', function(e){
            const visible = tooltip.getAttribute('data-visible') === 'true';
            if(visible) hideTooltip(); else showTooltip();
            // evitar que el click propague y cierre por el document listener inmediatamente:
            e.stopPropagation();
        });

        // cerrar con Esc
        document.addEventListener('keydown', function(e){
            if(e.key === 'Escape') hideTooltip();
        });

        // cerrar si hacen click fuera
        document.addEventListener('click', function(e){
            if (!helpBtn.contains(e.target) && !tooltip.contains(e.target)) {
                hideTooltip();
            }
        });
    })();

    document.getElementById("satisfactionForm").addEventListener("submit", async function(e) {
    e.preventDefault();
    
    const data = {
        name: document.getElementById("name").value,
        email: document.getElementById("email").value,
        comment: document.getElementById("comment").value
    };

    try {
        const response = await fetch("/send-feedback", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(data)
        });

        const result = await response.json();
        if (response.ok) {
            alert("✅ Gracias por tu comentario, fue enviado correctamente.");
            this.reset();
        } else {
            alert("❌ Error: " + result.detail);
        }
    } catch (error) {
        alert("❌ No se pudo conectar con el servidor.");
    }
});
});