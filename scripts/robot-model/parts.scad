// Assembly coordinates and joints come from picar-cad, GPL-3.0-or-later.
// OPENSCADPATH must contain the CAD repository's scad directory.
include <parameters.scad>
include <rc_params.scad>
include <suspension/front_chassis/computed_params.scad>
include <suspension/rear_axle/arm_hub_params.scad>
include <suspension/rear_axle/hardware_params.scad>
include <suspension/rear_axle/structure_params.scad>

use <lib/plist.scad>
use <lib/transforms.scad>
use <head/head_neck.scad>
use <head/head_mount.scad>
use <suspension/chassis_dimensions.scad>
use <suspension/computed.scad>
use <suspension/front_chassis/front_frame_util.scad>
use <suspension/wishbone_arms/util.scad>
use <suspension/knuckle/knuckle.scad>
use <suspension/rc_wheels.scad>
use <suspension/rear_chassis/computed_params.scad>
use <suspension/rear_chassis/rear_chassis.scad>
use <suspension/rear_suspension_assembly.scad>
use <placeholders/rc_touring_wheel.scad>

part = "pan";
side = -1;
pan_pivot = [0, front_chassis_head_center_y(), front_chassis_head_mount_z()];
tilt_local = _head_neck_tilt_pivot();
tilt_pivot = pan_pivot + _head_neck_pan_offset()
             + [tilt_local[1], -tilt_local[0], tilt_local[2]];
echo(rig=[pan_pivot, tilt_pivot]);

if (part == "pan") {
  translate(pan_pivot)
    head_neck(center_pan_servo_slot=true, show_head=false,
              show_pan_servo=true, show_tilt_servo=true,
              show_pan_servo_horn=true, show_pan_servo_bolts=true,
              show_pan_servo_nuts=true, show_tilt_servo_bolts=true,
              show_tilt_servo_nuts=true, pan_servo_rotation=0,
              tilt_servo_rotation=0);
} else if (part == "tilt") {
  c = head_tilt_axis_position();
  translate(pan_pivot)
    translate(_head_neck_pan_offset())
      rotate([0, 0, -90])
        translate(tilt_local)
          rotate([90, 0, 0])
            translate([-c[0], head_front_height / 2 - c[1], -head_front_width / 2])
              rotate([0, 90, 0])
                head_mount(show_frame_bolts=true, show_frame_nuts=true,
                            show_camera=true, show_camera_bolts=true,
                            show_camera_nuts=true, show_ir_case=true,
                            show_ir_case_bolts=true, show_ir_case_nuts=true,
                            show_ir_led=true, show_ir_case_rail=true,
                            show_ir_case_rail_bolts=true, show_ir_case_rail_nuts=true,
                            show_servo_horn=true, show_servo_horn_screws=true,
                            show_servo_horn_bolt=true);
} else if (part == "front-wheel") {
  barrel_size = front_lower_arm_mount_cutout_size();
  barrel_y = front_bulkhead_len - front_bulkhead_barrel_y_offset - barrel_size[1];
  bulkhead_w = front_bulkhead_w + front_bulkhead_barrel_hinge_w * 2;
  arm_offset = front_lower_arm_hinge_barrel_hole_offset
               + front_bulkhead_barrel_pin_hole_offset + front_lower_arm_hinge_barrel_hole_d;
  scale([-side, 1, 1])
    translate([-bulkhead_w / 2 + arm_offset,
               front_lower_arm_ball_stud_y_pos() - front_lower_arm_lower_hinge_barrel_h + barrel_y,
               suspension_chassis_mount_h + knuckle_total_len / 2
               - knuckle_ball_stud_mount_outer_d / 2 + front_bulkhead_housing_h / 2])
      knuckle_left(show_knuckle=false, show_lower_arm=false, show_upper_arm=false,
                    show_knuckle_bushing=false, show_knuckle_inner_bearing=false,
                    show_knuckle_outer_bearing=false, show_knuckle_socket_plug=false,
                    show_knuckle_tie_rod=false, show_lower_arm_ball_stud=false,
                    show_upper_arm_ball_stud=false)
        rc_knuckle_wheel(show_tire=true);
} else if (part == "rear-wheel") {
  layout = rear_chassis_layout(min_width=suspension_chassis_width());
  size = rear_chassis_size(layout);
  center_y = (plist_get("min_y", layout) + plist_get("max_y", layout)) / 2;
  p = rear_suspension_wheel_origin(rear_housing_spec, rear_lower_arm_spec,
                                    rear_hub_spec, rear_wheel_axle_spec,
                                    rc_wheel_plist, rear_axle_settings);
  translate([0, front_chassis_y_joint_2_end, 0])
    rotate([0, 0, 180])
      with_anchor([0, 1, 1], size, centered=true)
        translate([0, -center_y, 0])
          translate(rear_suspension_chassis_datum(layout, suspension_chassis_mount_h, 0))
            rotate([0, 0, 180])
              translate([side * p[0], p[1], p[2]])
                rotate([0, side * 90, 0])
                  rc_touring_wheel(pl=rc_wheel_plist, anchor=[0, 0, 1],
                                   show_tire=true, slot_mode=false, clearance=0);
}
