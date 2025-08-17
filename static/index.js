class StringArtSimulator {
    constructor() {
        this.PINS = 240;
        this.sequence = [];
        this.currentStep = 0;
        this.isAnimating = false;
        this.animationSpeed = 500;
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
        document.getElementById('imageInput').addEventListener('change', (e) => this.loadImage(e));
        document.getElementById('sequenceInput').addEventListener('input', (e) => this.loadSequence(e));
        document.getElementById('startBtn').addEventListener('click', () => this.startAnimation());
        document.getElementById('pauseBtn').addEventListener('click', () => this.pauseAnimation());
        document.getElementById('nextBtn').addEventListener('click', () => this.nextStep());
        document.getElementById('prevBtn').addEventListener('click', () => this.previousStep());
        document.getElementById('resetBtn').addEventListener('click', () => this.reset());
        document.getElementById('speedSlider').addEventListener('input', (e) => this.updateSpeed(e));
        // Tecla Espacio = siguiente paso
        document.addEventListener('keydown', (e) => {
            if (e.code === 'Space') {
                e.preventDefault(); // evita scroll con espacio
                this.nextStep();
            }
        });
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
        // String canvas - fondo blanco
        this.stringCtx.fillStyle = '#ffffff';
        this.stringCtx.fillRect(0, 0, this.stringCanvas.width, this.stringCanvas.height);
        this.drawPins();
    }
    drawPins() {
        this.stringCtx.fillStyle = '#cccccc';
        this.pinCoords.forEach((pin, index) => {
            this.stringCtx.beginPath();
            this.stringCtx.arc(pin.x, pin.y, 3, 0, 2 * Math.PI);
            this.stringCtx.fill();
            
            // Mostrar número del pin cada 20 pins
            if (index % 20 === 0) {
                this.stringCtx.fillStyle = '#888888';
                this.stringCtx.font = '12px Arial';
                this.stringCtx.textAlign = 'center';
                this.stringCtx.fillText(index.toString(), pin.x, pin.y - 10);
                this.stringCtx.fillStyle = '#cccccc';
            }
        });
    }
    loadImage(event) {
        const file = event.target.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = (e) => {
            const img = new Image();
            img.onload = () => {
                // Redimensionar imagen para que quepa en el canvas
                const scale = Math.min(
                    this.originalCanvas.width / img.width,
                    this.originalCanvas.height / img.height
                );
                
                const newWidth = img.width * scale;
                const newHeight = img.height * scale;
                const x = (this.originalCanvas.width - newWidth) / 2;
                const y = (this.originalCanvas.height - newHeight) / 2;
                
                this.originalCtx.fillStyle = '#fff';
                this.originalCtx.fillRect(0, 0, this.originalCanvas.width, this.originalCanvas.height);
                this.originalCtx.drawImage(img, x, y, newWidth, newHeight);
            };
            img.src = e.target.result;
        };
        reader.readAsDataURL(file);
    }
    loadSequence(event) {
        const text = event.target.value.trim();
        if (!text) {
            this.sequence = [];
            return;
        }
        try {
            this.sequence = text.split(',').map(num => {
                const parsed = parseInt(num.trim());
                if (isNaN(parsed) || parsed < 0 || parsed >= this.PINS) {
                    throw new Error(`Número inválido: ${num}`);
                }
                return parsed;
            });
            
            this.updateProgressInfo();
            document.getElementById('startBtn').disabled = false;
            document.getElementById('nextBtn').disabled = false;
        } catch (error) {
            alert('Error en la secuencia: ' + error.message);
            this.sequence = [];
        }
    }
    startAnimation() {
        if (this.sequence.length === 0) {
            alert('Por favor, carga una imagen y una secuencia válida primero.');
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
        // Reiniciar canvas para redibujar hasta el paso anterior
        this.initializeCanvas();
        let lastStep = this.currentStep - 1;
        for (let i = 0; i < lastStep; i++) {
            const fromPin = this.sequence[i];
            const toPin = this.sequence[i + 1];
            this.drawLine(fromPin, toPin);
        }
        this.currentStep = lastStep;
        const fromPin = this.sequence[this.currentStep - 1] ?? 0;
        const toPin = this.sequence[this.currentStep];
        this.updateStepDisplay(fromPin, toPin);
        this.updateProgressInfo();
    }
    drawLine(fromPin, toPin) {
        const fromCoord = this.pinCoords[fromPin];
        const toCoord = this.pinCoords[toPin];
        
        this.stringCtx.strokeStyle = '#000000';
        this.stringCtx.lineWidth = 0.8;
        this.stringCtx.globalAlpha = 0.25;
        
        this.stringCtx.beginPath();
        this.stringCtx.moveTo(fromCoord.x, fromCoord.y);
        this.stringCtx.lineTo(toCoord.x, toCoord.y);
        this.stringCtx.stroke();
        
        this.stringCtx.globalAlpha = 1.0;
    }
    updateStepDisplay(fromPin, toPin) {
        document.getElementById('stepDisplay').textContent = `Pin ${fromPin + 1} → Pin ${toPin + 1}`;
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
        document.getElementById('startBtn').disabled = this.sequence.length === 0;
    }
}
// Inicializar la aplicación cuando se carga la página
document.addEventListener('DOMContentLoaded', () => {
    new StringArtSimulator();
});