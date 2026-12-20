import math
import random

import numpy as np
from panda3d.core import NodePath
from panda3d.core import Point3, Vec3, Quat
from panda3d.core import OmniBoundingVolume
from panda3d.core import Shader, ShaderBuffer, GeomEnums


class Vegetation:

    def __init__(self, model_path, model_scale, color_scale=None,
                 fade_out_range=20.0, base_density=0.04, z_min=0.01):
        self.fade_out_range = fade_out_range
        self.base_density = base_density
        self.z_min = z_min

        self.model_path = model_path
        self.model_scale = model_scale
        self.color_scale = color_scale

    def generate(self, parent, heightfield_img):
        positions = self.get_positions(parent, heightfield_img)
        mat_plants = []

        for pos in positions:
            pos_w = Point3(*pos)
            normal = parent.island.top_island.calc_normal_from_heightmap(pos_w.x + 257 / 2, pos_w.y + 257 / 2)
            mat_data = self.transform_plant(pos_w, normal)
            mat_plants.append(mat_data)

        self.vegetation(parent, mat_plants)

    def get_positions(self, parent, heightfield_img):
        height_arr = heightfield_img[:, :, 0].astype(np.float32)
        world_z_arr = (height_arr / 255.) * parent.island.top_height
        y_indices, x_indices = np.where(world_z_arr > self.z_min)
        z_coords = world_z_arr[y_indices, x_indices]

        vegetation_positions = np.column_stack((
            x_indices.astype(np.float32),
            y_indices.astype(np.float32),
            z_coords
        ))

        dx = vegetation_positions[:, 0] - parent.town_raw_center.x
        dy = vegetation_positions[:, 1] - parent.town_raw_center.y
        distances = np.sqrt(dx ** 2 + dy ** 2)

        spawn_probability = (distances - parent.town_radius * 1.2) / self.fade_out_range
        spawn_probability = np.clip(spawn_probability, 0.0, 1.0)
        final_probability = spawn_probability * self.base_density

        random_values = np.random.rand(len(vegetation_positions))
        keep_mask = random_values < final_probability

        offset_arr = np.array(list(parent.offset), dtype=np.float32)
        vegetation_positions = vegetation_positions[keep_mask] + offset_arr
        return vegetation_positions

    def vegetation(self, parent, matrices):
        arr_matrices = np.array(matrices, dtype=np.float32)
        raw_buffer_data = arr_matrices.tobytes()
        model = base.loader.load_model(f'models/{self.model_path}')

        if self.color_scale is not None:
            # Set the color to white first, since the color of plant1 didn't change with just set_color_scale.
            model.set_color(1, 1, 1, 1)
            model.set_color_scale(*self.color_scale, 1)

        model.flatten_light()
        model.reparent_to(parent)
        model.set_pos(0, 0, 0)
        model.set_hpr(0, 0, 0)

        # Prevent curling.
        for geom_np in model.find_all_matches("**/+GeomNode"):
            geom_nd = geom_np.node()
            geom_nd.set_bounds(OmniBoundingVolume())
            geom_nd.set_final(True)

        # Set the number of instances.
        instance_cnt = len(matrices)
        model.set_instance_count(instance_cnt)
        # Set shader.
        model.set_shader(Shader.load(Shader.SL_GLSL, vertex='shaders/instancing_v.glsl', fragment='shaders/instancing_f.glsl'))
        model.set_shader_input("instanced_object", ShaderBuffer('DataBuffer', raw_buffer_data, GeomEnums.UH_static))

    def calc_hpr(self, normal):
        up = Vec3.up()
        # Calculate the angle in radians from the dot product of two vectors,
        # and prevent the result from exceeding the range of -1.0 to 1.0 due to floating-point error.
        dot = max(-1.0, min(1.0, up.dot(normal)))
        angle_rad = math.acos(dot)
        # Find the rotation axis (cross product).
        axis = up.cross(normal)

        if axis.length_squared() <= 0.001:
            return None

        axis.normalize()
        quat = Quat()
        quat.set_from_axis_angle_rad(angle_rad, axis)
        return quat.get_hpr()

    def transform_plant(self, pos, normal):
        """Using a dummy NodePath, calculate the plant's translation, rotation,
            and scaling, and store the results in a temporary list.
        """
        dummy_np = NodePath('dummy_transform')
        dummy_np.set_pos(pos)
        dummy_np.set_scale(self.model_scale)

        if (hpr := self.calc_hpr(normal)) is None:
            dummy_np.set_h(random.uniform(0, 360))
        else:
            dummy_np.set_hpr(hpr)
            dummy_np.set_h(dummy_np, random.uniform(0, 360))

        mat = dummy_np.get_mat()
        # Convert to a flat list.
        mat_data = [mat.get_cell(r, c) for r in range(4) for c in range(4)]
        return mat_data