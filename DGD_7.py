import tkinter as tk
from tkinter import ttk
import cv2
import cv2.aruco as aruco
import threading
import time
from PIL import Image, ImageTk

class FPVTrackerApp:
    """
    A comprehensive FPV drone race tracking application.
    Features a unified, full-screen UI after a multi-step setup.
    """
    def __init__(self, root_window):
        self.root = root_window
        self.root.title("FPV Race Tracker")
        self.root.config(bg="#2c3e50")
        self.root.geometry("500x450") # Adjusted size for setup

        # --- High-Level State ---
        self.race_config = None
        self.is_video_running = False
        self.video_thread = None
        self.last_frame = None

        # --- Race Progress Tracking ---
        self.drone_progress = []
        self.wrong_gate_timers = [] 
        self.WRONG_GATE_INDICATOR_DURATION = 2 # seconds

        # --- ArUco Detection Setup ---
        self.aruco_dict = aruco.getPredefinedDictionary(aruco.DICT_4X4_50)
        self.aruco_params = aruco.DetectorParameters()
        self.detector = aruco.ArucoDetector(self.aruco_dict, self.aruco_params)
        
        # --- GUI Elements ---
        self.container = tk.Frame(self.root, bg="#2c3e50")
        self.container.pack(expand=True, fill="both")
        self.video_capture = None

        self.show_race_config_setup() # Start with the modified first step
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

    # --------------------------------------------------------------------
    # SETUP LOGIC
    # --------------------------------------------------------------------

    def clear_container(self):
        for widget in self.container.winfo_children():
            widget.destroy()

    def show_race_config_setup(self):
        """Step 1: Configure Drones, Gates, and Laps."""
        self.clear_container()
        self.root.attributes('-fullscreen', False)
        self.root.geometry("500x450") # Adjusted height

        title = tk.Label(self.container, text="Step 1: Configure Race", bg="#2c3e50", fg="white", font=("Helvetica", 16))
        title.pack(pady=(20, 20))
        
        # --- Number of Drones ---
        drones_frame = tk.Frame(self.container, bg="#2c3e50")
        drones_frame.pack(pady=5)
        tk.Label(drones_frame, text="Number of Drones:", bg="#2c3e50", fg="white", font=("Helvetica", 12)).pack(side="left", padx=10)
        self.num_drones_var = tk.IntVar(value=4)
        # Updated spinbox to max of 9 for the 3x3 grid
        ttk.Spinbox(drones_frame, from_=1, to=9, textvariable=self.num_drones_var, width=10, font=("Helvetica", 10)).pack(side="left")

        # --- Removed Conditional Layout Frame ---
        # The layout is now determined automatically

        # --- Number of Gates ---
        gates_frame = tk.Frame(self.container, bg="#2c3e50")
        gates_frame.pack(pady=5)
        tk.Label(gates_frame, text="Number of Gates:", bg="#2c3e50", fg="white", font=("Helvetica", 12)).pack(side="left", padx=10)
        self.num_gates_var = tk.IntVar(value=5)
        ttk.Spinbox(gates_frame, from_=1, to=20, textvariable=self.num_gates_var, width=10, font=("Helvetica", 10)).pack(side="left")

        # --- Number of Laps ---
        laps_frame = tk.Frame(self.container, bg="#2c3e50")
        laps_frame.pack(pady=5)
        tk.Label(laps_frame, text="Number of Laps:", bg="#2c3e50", fg="white", font=("Helvetica", 12)).pack(side="left", padx=10)
        self.num_laps_var = tk.IntVar(value=3)
        ttk.Spinbox(laps_frame, from_=1, to=10, textvariable=self.num_laps_var, width=10, font=("Helvetica", 10)).pack(side="left")

        next_btn = ttk.Button(self.container, text="Next", command=self.show_gate_id_setup)
        next_btn.pack(pady=20)
        
    def show_gate_id_setup(self):
        """Step 2: Assign Gate IDs."""
        self.clear_container()
        title = tk.Label(self.container, text="Step 2: Assign Gate IDs", bg="#2c3e50", fg="white", font=("Helvetica", 16))
        title.pack(pady=(20, 20))

        canvas = tk.Canvas(self.container, bg="#2c3e50", highlightthickness=0)
        scrollbar = ttk.Scrollbar(self.container, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)
        scrollable_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        self.gate_id_entries = []
        for i in range(self.num_gates_var.get()):
            frame = tk.Frame(scrollable_frame, bg="#2c3e50")
            frame.pack(pady=5, fill='x', expand=True)
            tk.Label(frame, text=f"Gate {i+1}", bg="#2c3e50", fg="white", font=("Helvetica", 10)).pack(side="left", padx=(10, 15))
            tk.Label(frame, text="ID A:", bg="#2c3e50", fg="white").pack(side="left")
            entry1 = ttk.Entry(frame, font=("Helvetica", 10), width=5)
            entry1.pack(side="left", padx=(5, 15))
            tk.Label(frame, text="ID B:", bg="#2c3e50", fg="white").pack(side="left")
            entry2 = ttk.Entry(frame, font=("Helvetica", 10), width=5)
            entry2.pack(side="left", padx=5)
            self.gate_id_entries.append((entry1, entry2))

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        enter_btn = ttk.Button(self.container, text="Enter", command=self.finish_setup)
        enter_btn.pack(pady=20, side="bottom")

    def finish_setup(self):
        """Step 3: Finalize config and start the race application."""
        gate_id_pairs = [(e1.get(), e2.get()) for e1, e2 in self.gate_id_entries]
        all_ids = [val for pair in gate_id_pairs for val in pair]

        if any(not a_id.isdigit() or a_id == "" for a_id in all_ids):
            print("Error: Please enter a valid number for all ID fields.")
            # Simple error display
            error_label = tk.Label(self.container, text="Error: Please enter a valid number for all ID fields.", fg="red", bg="#2c3e50")
            error_label.pack(side="bottom", pady=5)
            return

        num_drones = self.num_drones_var.get()
        layout_config = None
        
        # --- NEW AUTOMATIC LAYOUT LOGIC ---
        if num_drones <= 4:
            layout_config = "2x2"
        else: # 5 to 9 drones
            layout_config = "3x3"
        # --- END OF NEW LOGIC ---

        self.race_config = {
            "num_drones": num_drones,
            "layout": layout_config, # This is now automatically set
            "num_gates": self.num_gates_var.get(), 
            "num_laps": self.num_laps_var.get(),
            "gate_ids": [[int(id1), int(id2)] for id1, id2 in gate_id_pairs]
        }
        self.race_config["all_valid_ids"] = set(int(val) for val in all_ids)
        
        print("--- Race Configuration ---", self.race_config, "--------------------------", sep='\n')
        
        # --- Start the main race application ---
        self.start_race_application()


    # --------------------------------------------------------------------
    # MAIN RACE APPLICATION LOGIC (NOW DYNAMIC)
    # --------------------------------------------------------------------

    def start_race_application(self):
        self.clear_container()
        self.root.attributes('-fullscreen', True)
        self.root.bind('<Escape>', lambda event: self.root.attributes('-fullscreen', False))

        self.reset_race() # Initialize drone progress structures dynamically
        self.video_capture = cv2.VideoCapture(0)
        self.video_capture.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
        self.video_capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)

        # --- Create main layout frames ---
        dashboard_frame = tk.Frame(self.container, bg="#2c3e50")
        dashboard_frame.pack(side="top", fill="x", pady=5) # Reduced padding
        
        video_frame = tk.Frame(self.container, bg="#34495e")
        video_frame.pack(side="top", fill="both", expand=True)

        controls_frame = tk.Frame(self.container, bg="#2c3e50")
        controls_frame.pack(side="bottom", fill="x", pady=5) # Reduced padding

        # --- Populate widgets ---
        self.create_dashboard_widgets(dashboard_frame)
        self.video_label = tk.Label(video_frame, bg="#34495e")
        self.video_label.pack(expand=True)
        
        self.toggle_btn = ttk.Button(controls_frame, text="Start Detection", command=self.toggle_video_feed, width=20)
        self.toggle_btn.pack(side="left", expand=True, padx=5)
        self.reset_btn = ttk.Button(controls_frame, text="Reset Race", command=self.reset_race, width=20)
        self.reset_btn.pack(side="left", expand=True, padx=5)

        self.update_gui() # Start the GUI update loop

    def create_dashboard_widgets(self, parent_frame):
        self.status_circles = []
        self.lap_status_labels = []
        MAX_CIRCLES_PER_ROW = 10 # Define a limit for circles on one line
        
        num_drones = self.race_config['num_drones']
        num_gates = self.race_config['num_gates']
        num_laps = self.race_config['num_laps']
        
        # Handle layout string parsing
        try:
            layout_rows, layout_cols = [int(n) for n in self.race_config['layout'].split('x')]
        except ValueError:
             print(f"Invalid layout string: {self.race_config['layout']}. Defaulting to 1x{num_drones}")
             layout_rows, layout_cols = 1, num_drones

        # Configure the parent frame's grid columns to be of equal weight
        for c in range(layout_cols):
            parent_frame.grid_columnconfigure(c, weight=1)
        
        for i in range(num_drones):
            # Calculate the dashboard grid position
            dash_row = i // layout_cols
            dash_col = i % layout_cols
            
            drone_frame = tk.Frame(parent_frame, bg="#2c3e50")
            # Use grid for the main drone frames
            drone_frame.grid(row=dash_row, column=dash_col, sticky="nsew", padx=5)
            
            tk.Label(drone_frame, text=f"Drone {i+1}:", bg="#2c3e50", fg="white", font=("Helvetica", 12, "bold")).pack() # Reduced font
            
            # This frame will hold the grid of circles, allowing them to wrap
            circles_container_frame = tk.Frame(drone_frame, bg="#2c3e50")
            circles_container_frame.pack()
            
            drone_circles = []
            
            for j in range(num_gates):
                # Calculate row and column for wrapping
                row = j // MAX_CIRCLES_PER_ROW
                col = j % MAX_CIRCLES_PER_ROW
                
                canvas = tk.Canvas(circles_container_frame, width=30, height=30, bg="#2c3e50", highlightthickness=0)
                canvas.grid(row=row, column=col, padx=2, pady=2) # Use grid for wrapping
                circle = canvas.create_oval(4, 4, 26, 26, fill="#7f8c8d", outline="#bdc3c7", width=2)
                drone_circles.append((canvas, circle))
            self.status_circles.append(drone_circles)

            lap_label = tk.Label(drone_frame, text=f"Lap: 1 / {num_laps}", bg="#2c3e50", fg="white", font=("Helvetica", 10)) # Reduced font
            lap_label.pack()
            self.lap_status_labels.append(lap_label)

    def toggle_video_feed(self):
        if not self.is_video_running:
            self.is_video_running = True
            self.toggle_btn.config(text="Stop Detection")
            self.video_thread = threading.Thread(target=self.video_processing_loop, daemon=True)
            self.video_thread.start()
        else:
            self.is_video_running = False
            self.toggle_btn.config(text="Start Detection")
    
    def video_processing_loop(self):
        """Dynamically splits the video feed based on the layout config."""
        while self.is_video_running:
            ret, frame = self.video_capture.read()
            if not ret: continue

            h, w, _ = frame.shape
            
            # Get dynamic layout
            try:
                layout_rows, layout_cols = [int(n) for n in self.race_config['layout'].split('x')]
                quad_h, quad_w = h // layout_rows, w // layout_cols
            except Exception as e:
                print(f"Error parsing layout, defaulting to 1x1: {e}")
                layout_rows, layout_cols = 1, 1
                quad_h, quad_w = h, w

            # Generate quadrant slices and offsets dynamically
            quadrants = []
            for r in range(layout_rows):
                for c in range(layout_cols):
                    y_start, y_end = r * quad_h, (r + 1) * quad_h
                    x_start, x_end = c * quad_w, (c + 1) * quad_w
                    quad_img = frame[y_start:y_end, x_start:x_end]
                    offset = (x_start, y_start)
                    quadrants.append((quad_img, offset))
            
            # Ensure we don't process more quadrants than we have drones
            num_drones = self.race_config['num_drones']
            
            for i, (quad_img, offset) in enumerate(quadrants):
                if i >= num_drones:
                    break # Stop if we've run out of drones

                drone_state = self.drone_progress[i]
                current_gate_idx = drone_state['gate']
                
                # Skip if drone has finished the race
                if drone_state['lap'] > self.race_config['num_laps']: 
                    continue
                
                corners, ids, _ = self.detector.detectMarkers(quad_img)
                if ids is None: 
                    continue
                
                aruco.drawDetectedMarkers(frame, [c + offset for c in corners], ids)
                
                gate_passed = False
                for marker_id in ids.flatten():
                    if marker_id in self.race_config["gate_ids"][current_gate_idx]:
                        drone_state['gate'] += 1
                        self.wrong_gate_timers[i] = 0
                        print(f"Drone {i+1} PASSED Gate {current_gate_idx + 1} on Lap {drone_state['lap']}!")
                        
                        # Check for lap completion
                        if drone_state['gate'] == self.race_config['num_gates']:
                            if drone_state['lap'] < self.race_config['num_laps']:
                                drone_state['lap'] += 1
                                drone_state['gate'] = 0 # Reset gate count for new lap
                            else:
                                drone_state['lap'] += 1 # Mark as finished
                        
                        gate_passed = True
                        break # Gate passed, no need to check other IDs for this drone
                
                if not gate_passed:
                    # If correct gate wasn't passed, check for a wrong gate
                    for marker_id in ids.flatten():
                        if marker_id in self.race_config["all_valid_ids"]:
                            self.wrong_gate_timers[i] = time.time()
                            break
            
            # Draw grid lines dynamically
            for r in range(1, layout_rows):
                cv2.line(frame, (0, r * quad_h), (w, r * quad_h), (0, 255, 0), 2)
            for c in range(1, layout_cols):
                cv2.line(frame, (c * quad_w, 0), (c * quad_w, h), (0, 255, 0), 2)

            self.last_frame = frame

    def update_gui(self):
        """Updates the GUI dynamically based on the number of drones."""
        if self.last_frame is not None and self.is_video_running:
            # Reduced video size for display
            img = cv2.cvtColor(cv2.resize(self.last_frame, (960, 540)), cv2.COLOR_BGR2RGB)
            img_tk = ImageTk.PhotoImage(image=Image.fromarray(img))
            self.video_label.config(image=img_tk)
            self.video_label.image = img_tk

        # This loop is now dynamic
        num_drones = self.race_config['num_drones']
        num_gates = self.race_config['num_gates']
        total_laps = self.race_config['num_laps']

        for i in range(num_drones):
            drone_state = self.drone_progress[i]
            gates_passed = drone_state['gate']
            current_lap = drone_state['lap']
            
            if current_lap > total_laps:
                self.lap_status_labels[i].config(text="Finished", fg="#2ecc71")
            else:
                self.lap_status_labels[i].config(text=f"Lap: {current_lap} / {total_laps}", fg="white")

            for j in range(num_gates):
                canvas, circle = self.status_circles[i][j]
                color = "#7f8c8d" # Default grey
                if j < gates_passed:
                    color = "#2ecc71" # Green for passed
                elif j == gates_passed and current_lap <= total_laps: # If it's the next gate
                    if time.time() - self.wrong_gate_timers[i] < self.WRONG_GATE_INDICATOR_DURATION:
                        color = "#e74c3c" # Red for wrong gate
                    else:
                        self.wrong_gate_timers[i] = 0 # Reset timer
                canvas.itemconfig(circle, fill=color)
        
        # Keep the update loop running
        self.root.after(30, self.update_gui)

    def reset_race(self):
        """Resets race progress for the dynamic number of drones."""
        if not self.race_config:
             # Failsafe if reset is called before config is set
            print("Reset called before race is configured.")
            return
            
        print("Resetting race progress.")
        num_drones = self.race_config['num_drones']
        self.drone_progress = [{'lap': 1, 'gate': 0} for _ in range(num_drones)]
        self.wrong_gate_timers = [0 for _ in range(num_drones)]

    def on_closing(self):
        print("Closing application...")
        self.is_video_running = False
        if self.video_thread: self.video_thread.join(timeout=0.2)
        if self.video_capture: self.video_capture.release()
        self.root.destroy()

if __name__ == "__main__":
    root = tk.Tk()
    app = FPVTrackerApp(root)
    root.mainloop()