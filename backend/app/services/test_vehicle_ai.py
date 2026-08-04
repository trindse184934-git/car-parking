from app.services.vehicle_ai_service import VehicleAIService



service = VehicleAIService()



result = service.capture_vehicle(
    camera_id=0
)



print(result)