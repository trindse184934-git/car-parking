from fastapi import APIRouter, Depends


from app.dependencies.auth import get_current_user


router = APIRouter(
    prefix="/users",
    tags=["Users"]
)



@router.get("/me")
def get_my_profile(
    current_user = Depends(get_current_user)
):

    return {
        "id": current_user.id,
        "email": current_user.email,
        "role": current_user.role,
        "status": current_user.status,
        "booking_blocked_until": current_user.booking_blocked_until,
    }
