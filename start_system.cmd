@echo off
echo Starting Game Coordination Server...
cd Game_Coordination_Server
start "Game Coordination Server" "Game_Coordination_System.exe"

echo Starting Indoor Localization System...
cd..
cd Indoor_Localization_System
start "Indoor Localization System" "Indoor_localization_system.exe"

echo Starting Delivery Planner and Vehicle Autopilot...
cd..
cd sample_code
start "Delivery Planner" cmd /c "python delivery_planner.py"
start "Vehicle Autopilot" cmd /c "python vehicle_autopilot.py"

cd ..

echo Starting Game Status and Score UI...
start "" "Game_Status_and_Score\game_status_n_score.html"

echo All systems started.
